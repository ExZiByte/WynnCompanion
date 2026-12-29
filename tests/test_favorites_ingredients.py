import json
import pathlib
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from unittest.mock import Mock,patch

import completion_tracker as ct
import dashboard_features as features
import event_alerts as ea
import ingredient_catalog as ic
import navigation_sync as nav
import server as app

Dashboard,Handler=features.extend(ct.CompletionDashboard,ct.CompletionHandler)

def events(now):
    return [{'id':'favorite','name':'Favorite event','schedule':now+120000,'locations':[{'event':{'x':1,'y':65,'z':3}}]},
            {'id':'other','name':'Non-favorite event','schedule':now+120000,'locations':[]},
            {'id':'unknown','name':'Unknown time','schedule':None,'locations':[]}]

def fixture():
    return {'results':[
        {'displayName':'Unplanned Fixture Ingredient','internalName':'fixture_internal','type':'ingredient','tier':'ingredient_2',
         'requirements':{'level':89,'professions':['armouring','weaponsmithing']},
         'droppedBy':[{'name':'Mob fixture','coords':[[1,65,3,10],[4,65,3,10],{'x':6,'y':65,'z':3},[300,65,400],[0,9999,0]]}]},
        {'displayName':'No coordinate ingredient','internalName':'fixture_none','type':'ingredient','tier':0},
        {'displayName':'not an ingredient','type':'weapon','requirements':{'level':1}}
    ]}

class TestAlerts(unittest.TestCase):
    def test_favorite_only_and_fresh(self):
        now=1_800_000_000_000
        snap={'data':events(now),'checked':now,'error':''}
        settings={'mode':'desktop','leadMinutes':5,'favorites':{'favorite':'Favorite event','unknown':'Unknown time'}}
        due=ea.event_alerts(snap,settings,{},now,120)
        self.assertEqual([x['event'] for x in due],['favorite'])
        self.assertIn('2 min',due[0]['body'])
        self.assertIn('1, 65, 3',due[0]['body'])
        self.assertFalse(ea.event_alerts(snap,settings,{due[0]['id']:now},now,120))
        self.assertFalse(ea.event_alerts(snap,{**settings,'leadMinutes':1},{},now,120))
        self.assertFalse(ea.event_alerts({**snap,'error':'failed'},settings,{},now,120))
        self.assertFalse(ea.event_alerts(snap,settings,{},now+300000,120))
        self.assertFalse(ea.event_alerts(snap,{**settings,'mode':'off'},{},now,120))
        self.assertEqual(ea.event_alerts(snap,{**settings,'leadMinutes':0},{},now+120001,120)[0]['event'],'favorite')
    def test_browser_dedup_persist_and_new_occurrence(self):
        with tempfile.TemporaryDirectory() as td:
            d=Dashboard(pathlib.Path(td)/'state.json')
            stamp=int(time.time()*1000);d.events.replace(events(stamp));a=d.event_alerts
            with self.assertRaises(ValueError):a.action({'action':'favorite','id':'missing','favorite':True})
            a.action({'action':'favorite','id':'favorite','favorite':True})
            a.action({'action':'settings','mode':'browser','leadMinutes':5})
            self.assertEqual(len(a.action({'action':'claim'})['alerts']),1)
            self.assertEqual(a.action({'action':'claim'})['alerts'],[])
            restarted=Dashboard(d.path);restarted.events.replace(events(stamp))
            self.assertEqual(restarted.event_alerts.action({'action':'claim'})['alerts'],[])
            restarted.events.replace(events(stamp+1000))
            self.assertEqual(len(restarted.event_alerts.action({'action':'claim'})['alerts']),1)
            restarted.event_alerts.action({'action':'favorite','id':'favorite','favorite':False})
            self.assertFalse(restarted.event_alerts.due())
    def test_native_send_only_favorite_and_test(self):
        with tempfile.TemporaryDirectory() as td:
            d=Dashboard(pathlib.Path(td)/'state.json');a=d.event_alerts
            d.events.replace(events(int(time.time()*1000)))
            a.action({'action':'favorite','id':'favorite','favorite':True})
            with patch.object(ea.shutil,'which',return_value='/usr/bin/notify-send'),patch.object(ea,'desktop_notify',return_value=True) as notification:
                a.action({'action':'settings','mode':'desktop','leadMinutes':5})
                a._send(a.due())
                notification.assert_called_once()
                self.assertIn('Favorite event',notification.call_args.args[0])
                self.assertFalse(a.due())
                a.action({'action':'test'})
                self.assertEqual(notification.call_count,2)
            with patch.object(ea.shutil,'which',return_value='/usr/bin/notify-send'),patch.object(ea.subprocess,'run') as call:
                call.return_value.returncode=0
                ea.desktop_notify('-unsafe <tag>','body')
                self.assertIn('--',call.call_args.args[0])
                self.assertNotIn('shell',call.call_args.kwargs)
                self.assertIn('-unsafe &lt;tag&gt;',call.call_args.args[0])

class TestIngredientFinder(unittest.TestCase):
    def test_catalog_normalization(self):
        rows=ic.normalize(fixture());self.assertEqual(len(rows),2)
        row=next(x for x in rows.values() if x['name']=='Unplanned Fixture Ingredient')
        self.assertNotIn(row['key'],nav.ITEMS)
        self.assertEqual(row['tier'],2);self.assertEqual(row['level'],89)
        self.assertEqual(row['sourceCount'],4)
        self.assertIn('armouring',row['professions'])
        other=next(x for x in rows.values() if x['name']=='No coordinate ingredient')
        self.assertEqual(other['sourceCount'],0);self.assertEqual(other['tier'],0)
        self.assertIsNone(other['level'])
        from_map=ic.normalize({'A standalone ingredient':{'type':'ingredient','tier':3}})
        self.assertEqual(next(iter(from_map.values()))['name'],'A standalone ingredient')
        with self.assertRaises(ValueError):ic.normalize({'results':[]})
    def test_catalog_api_and_navigation(self):
        with tempfile.TemporaryDirectory() as td:
            d=Dashboard(pathlib.Path(td)/'state.json');d.api.get=Mock(return_value=fixture())
            d.ingredients.source.replace(d.ingredients.fetch())
            d.api.get.assert_called_once_with('item/database?fullResult','ITEMS',limit=48_000_000)
            report=d.ingredients.report();self.assertTrue(report['loaded'])
            row=next(x for x in report['data'] if x['name']=='Unplanned Fixture Ingredient')
            self.assertNotIn('locations',row)
            n=nav.Navigation(d);n.lookup.fetch=Mock()
            n.status=Mock(return_value={'status':'ready','position':{'x':300,'y':65,'z':400}})
            result=n.locations(row['key'])
            self.assertEqual(result['locations'][result['bestIndex']]['nearbyCount'],3)
            self.assertEqual(result['locations'][result['nearestIndex']]['x'],300)
            n.lookup.fetch.assert_not_called()
            n.bridge_dir=Mock(return_value=pathlib.Path(td))
            result=n.place({'key':row['key'],'x':1,'y':65,'z':3})
            self.assertEqual(result['status'],'queued')
            self.assertEqual(json.loads((pathlib.Path(td)/'navigation_request.json').read_text())['label'],row['name'])
            with self.assertRaises(ValueError):n.locations('ingredient:forged')
            no_coords=next(x for x in report['data'] if x['sourceCount']==0)
            n.lookup.fetch.return_value=[]
            self.assertEqual(n.locations(no_coords['key'])['locations'],[])
            n.lookup.fetch.assert_called_once()
    def test_http_routes_and_removal(self):
        with tempfile.TemporaryDirectory() as td:
            d=Dashboard(pathlib.Path(td)/'state.json');d.ingredients.source.replace(ic.normalize(fixture()));d.events.replace(events(int(time.time()*1000)))
            srv=app.ThreadingHTTPServer(('127.0.0.1',0),Handler);srv.dashboard=d
            thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(srv.server_address[1])
            def get(path):
                with urlopen(base+path) as r:return json.load(r)
            def post(path,p,origin=None):
                headers={'Content-Type':'application/json'}
                if origin:headers['Origin']=origin
                with urlopen(Request(base+path,data=json.dumps(p).encode(),headers=headers)) as r:return json.load(r)
            try:
                with urlopen(base+'/') as r:
                    html=r.read();self.assertIn(b'ingredient-finder.js',html);self.assertNotIn(b'market-tracker.js',html)
                self.assertEqual(get('/api/ingredients')['total'],2)
                self.assertIn('favorite',post('/api/world-events/alerts',{'action':'favorite','id':'favorite','favorite':True})['favorites'])
                post('/api/world-events/alerts',{'action':'settings','mode':'browser','leadMinutes':5})
                self.assertTrue(get('/api/world-events')['alertDue'])
                self.assertEqual(len(post('/api/world-events/alerts',{'action':'claim'})['alerts']),1)
                with self.assertRaises(HTTPError) as e:post('/api/world-events/alerts',{'action':'favorite','id':'favorite','favorite':False},'https://bad.example')
                self.assertEqual(e.exception.code,403)
                with self.assertRaises(HTTPError) as e:get('/api/market/board')
                self.assertEqual(e.exception.code,404)
            finally:srv.shutdown();srv.server_close();thread.join(2)
if __name__=='__main__':unittest.main()
