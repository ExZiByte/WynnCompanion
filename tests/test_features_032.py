import json
import os
import pathlib
import stat
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from unittest.mock import Mock, patch

import completion_tracker as ct
import content_sources as cs
import dashboard_features as features
import profession_sync as ps
import server as app
import wynn_api as api
from test_completion_tracker import payload
from test_account_sync import A,P

Dashboard,Handler=features.extend(ct.CompletionDashboard,ct.CompletionHandler)
TOKEN='fixture-only-token-not-real'
def response(data,headers=None):
    r=Mock()
    r.__enter__=Mock(return_value=r);r.__exit__=Mock(return_value=False)
    r.read.return_value=json.dumps(data).encode()
    r.headers=headers or {};r.status=200
    return r

def wiki_fixture():
    normal=''.join(f'<tr><td><a>Quest {i}</a><sup>[1]</sup></td><td>{i}</td><td>Other</td></tr>' for i in range(1,61))
    minis='<tr><td>Gather Hemp I</td><td>10</td></tr>'
    return ('<html><table><tr><th>Quest Name</th><th>Combat Lv. Min.</th><th>Other</th></tr>'+normal
          +'</table><table><tr><th>Miniquest Name</th><th>Min. Level</th></tr>'+minis
          +'</table><table><tr><th>Quest Name</th><th>Version Removed/Replaced</th></tr><tr><td>Removed Quest</td><td>2.0</td></tr></table></html>')

def event_fixture():
    return [{'name':'Fixture event','internalName':'fixture','level':65,'difficulty':'MEDIUM','length':'SHORT',
      'schedule':'2026-12-29T16:30:00+00:00','location':[{'event':{'x':10,'y':64,'z':-23},
      'spawn':{'x':11,'y':64,'z':-24},'reward':{'x':12,'y':64,'z':-25}}],
      'requirements':[{'type':'COMBAT_LEVEL','value':60}],'rewardPerLevel':{'65':['Reward']}},
      {'name':'Unknown schedule','internalName':'unknown','schedule':None,'location':[]}]

class NewFeatures(unittest.TestCase):
    def test_wiki_current_tables_alias_and_unknown(self):
        rows=cs.parse_quests(wiki_fixture())
        self.assertEqual(len(rows),61)
        self.assertNotIn('Removed Quest',[x['name'] for x in rows])
        self.assertIn('Quest 1',[x['name'] for x in rows])
        todo=cs.outstanding_quests(['Quest 1','Mini-Quest - Gather Hemp I'],rows)
        self.assertEqual(len(todo),59)
        self.assertIsNone(cs.outstanding_quests(None,rows))
        self.assertEqual(cs.outstanding_quests(['Taproot'],[{'name':'Realm of Light II - Taproot','mini':False}]),[])
        with self.assertRaises(ValueError):cs.parse_quests('<html>Access denied</html>')
        self.assertIsNone(cs.outstanding_named({'list':None},[{'name':'A'}]))
        self.assertEqual(cs.outstanding_named({'list':[{'name':'A','count':1}]},[{'name':'A'},{'name':'B'}]),[{'name':'B'}])

    def test_event_schema_and_schedule(self):
        rows=cs.normalize_events(event_fixture())
        self.assertEqual(rows[0]['locations'][0]['event'],{'x':10,'y':64,'z':-23})
        self.assertEqual(rows[0]['schedule'],1798561800000)
        self.assertIsNone(rows[1]['schedule'])
        self.assertIsNone(cs.schedule_ms('2026-12-29T16:30:00'))
        self.assertIsNone(cs.coord({'x':True,'y':65,'z':0}))

    def test_auth_storage_headers_rate_and_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            path=pathlib.Path(td)/'api-token.json'
            client=api.WynnApi(path)
            headers={'UserType':'TOKEN','RateLimit-Limit':'120','RateLimit-Remaining':'119','RateLimit-Reset':'40','RateLimit-Bucket':'MAP'}
            opener=Mock();opener.open.return_value=response({'quests':300},headers)
            with patch.object(api,'build_opener',return_value=opener):
                client.save(TOKEN)
                self.assertTrue(client.report()['authenticated'])
                self.assertEqual(client.report()['buckets']['MAP']['remaining'],119)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
                self.assertNotIn(TOKEN,json.dumps(client.report()))
                client.get('map/quests')
                self.assertEqual(opener.open.call_args.args[0].get_header('Authorization'),'Bearer '+TOKEN)
                with self.assertRaises(ValueError):client.open('https://example.org/v3/map/quests','MAP')
                opener.open.return_value=response({'quests':300},{'RateLimit-Bucket':'MAP','RateLimit-Limit':'120','RateLimit-Remaining':'0','RateLimit-Reset':'60'})
                client.get('map/quests')
                with self.assertRaises(api.ApiCooldown):client.get('map/quests')
                client.remove()
                self.assertFalse(path.exists());self.assertEqual(client.report()['mode'],'guest')
                opener.open.return_value=response({'quests':300},{'RateLimit-Limit':'50','RateLimit-Remaining':'49','RateLimit-Bucket':'MAP'})
                client.get('map/quests')
                self.assertIsNone(opener.open.call_args.args[0].get_header('Authorization'))
                with self.assertRaises(ValueError):client.save(TOKEN)
                self.assertFalse(path.exists())
    def test_auth_bad_token_does_not_replace(self):
        with tempfile.TemporaryDirectory() as td:
            client=api.WynnApi(pathlib.Path(td)/'api-token.json')
            with patch.object(client,'test',return_value=('MAP',{'remaining':119,'limit':120,'resetAt':None,'observedAt':1})):
                client.save(TOKEN)
            with patch.object(client,'test',side_effect=ValueError('Rejected')):
                with self.assertRaises(ValueError):client.save('different-failed-token')
            self.assertEqual(json.loads(client.path.read_text())['token'],TOKEN)
    def test_profile_client_uses_existing_capture(self):
        client=Mock()
        client.open.return_value=response(payload())
        result=ps.fetch_profile(P,client)
        self.assertIn(A,result['characters'])
        url,bucket=client.open.call_args.args
        self.assertTrue(url.endswith('?fullResult'));self.assertEqual(bucket,'PLAYER')
    def test_new_http_routes_and_privacy(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'WYNN_COMPANION_CONFIG_DIR':td}):
            root=pathlib.Path(td)
            d=Dashboard(root/'state.json')
            d._schedule=Mock()
            d._sync().update(player=P,selectedCharacter=A)
            d._sync_fetch=Mock(side_effect=lambda player:ps.normalize_profile(payload()))
            d.background_media.success=Mock()
            d._query(0,P)
            d._quest_fetch=Mock(return_value=303)
            d.quest_catalog.fetch=lambda:cs.parse_quests(wiki_fixture())
            d.raid_catalog.fetch=lambda:[{'name':'Nest of the Grootslangs','level':50}]
            d.trial_catalog.fetch=lambda:[{'name':'Hazardous Hike','level':50}]
            d.events.fetch=lambda:cs.normalize_events(event_fixture())
            d.completion_report();d.events_report()
            end=time.time()+3
            while time.time()<end and any(s.busy for s in (d.quest_catalog,d.raid_catalog,d.trial_catalog,d.events)):
                time.sleep(.01)
            srv=app.ThreadingHTTPServer(('127.0.0.1',0),Handler);srv.dashboard=d
            th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
            base='http://127.0.0.1:'+str(srv.server_address[1])
            def get(path):
                with urlopen(base+path) as r:return json.load(r)
            def post(path,p,origin=None):
                headers={'Content-Type':'application/json'}
                if origin:headers['Origin']=origin
                with urlopen(Request(base+path,data=json.dumps(p).encode(),headers=headers)) as r:return json.load(r)
            try:
                self.assertEqual(get('/api/world-events')['data'][0]['name'],'Fixture event')
                report=get('/api/completion')
                self.assertEqual(len(report['catalogs']['quests']['data']),61)
                self.assertTrue(report['characters'])
                self.assertEqual(post('/api/completion/import-catalog',{'html':wiki_fixture()})['count'],61)
                with patch.object(d.api,'test',return_value=('MAP',{'remaining':119,'limit':120,'resetAt':None,'observedAt':1})):
                    self.assertTrue(post('/api/wynn-auth',{'action':'save','token':TOKEN})['authenticated'])
                self.assertTrue(get('/api/wynn-auth')['configured'])
                self.assertNotIn(TOKEN,json.dumps(get('/api/state')))
                self.assertNotIn(TOKEN,(root/'state.json').read_text())
                self.assertFalse(get('/api/completion')['available'])
                with self.assertRaises(HTTPError) as exc:post('/api/wynn-auth',{'action':'remove'},'https://evil.example')
                self.assertEqual(exc.exception.code,403)
                post('/api/wynn-auth',{'action':'remove'})
                self.assertFalse((root/'api-token.json').exists())
                # Use a known cached location, fake the bridge status, no arbitrary coordinates.
                nav=Mock();nav.lock=threading.Lock();nav.bridge_dir.return_value=root;nav.status.return_value={'status':'ready'}
                with patch.object(Handler,'nav',return_value=nav):
                    r=post('/api/world-events/beacon',{'event':'fixture','location':0})
                self.assertEqual(r['x'],10)
                self.assertEqual(json.loads((root/'navigation_request.json').read_text())['label'],'Fixture event')
                with urlopen(base+'/') as r:self.assertIn(b'world-events.js',r.read())
            finally:srv.shutdown();srv.server_close();th.join(2)

if __name__=='__main__':unittest.main()
