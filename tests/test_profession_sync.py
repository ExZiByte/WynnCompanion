"""Run from the combined app folder: python3 -m unittest discover -s tests -p 'test_profession_sync.py'."""
import contextlib
import copy
import io
import json
import pathlib
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import profession_sync as ps
import server as app

A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'
PLAYER='33333333-3333-4333-8333-333333333333'

def fixture(level=40):
    return {'username':'TestPlayer','uuid':PLAYER,'activeCharacter':A,
            'characters':{A:{'type':'MAGE','level':105,'professions':{
                   name:{'level':level if name=='scribing' else 1,'xpPercent':32.5}
                   for name in ps.PROFESSIONS}},
                          B:{'type':'ARCHER','level':23,'professions':{'cooking':{'level':20,'xpPercent':10}}}}}

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=pathlib.Path(self.tmp.name)/'state.json'
        self.d=ps.SyncedDashboard(self.path)
        self.d._sync()['player']=PLAYER
    def tearDown(self):self.tmp.cleanup()
    def select(self,level=40):
        self.d._sync()['profile']=ps.normalize_profile(fixture(level))
        return self.d.action({'action':'profession_select','character':A})
    def test_defaults_and_profile(self):
        self.assertEqual(self.d.profession_report()['intervalSeconds'],20)
        p=ps.normalize_profile(fixture())
        self.assertEqual(set(p['characters'][A]['professions']),set(ps.PROFESSIONS))
        self.assertEqual(p['activeCharacter'],A)
        self.assertEqual(p['characters'][A]['professions']['scribing']['xpPercent'],32.5)
        self.assertEqual(ps.player_identifier('Test_Player'),'Test_Player')
        with self.assertRaises(ValueError):ps.player_identifier('https://other.com')
    def test_full_result_flag(self):
        class Resp(io.BytesIO):
            def __enter__(self):return self
            def __exit__(self,*_):self.close()
        with patch.object(ps,'build_opener') as opener:
            opener.return_value.open.return_value=Resp(json.dumps(fixture()).encode())
            ps.fetch_profile(PLAYER)
            self.assertEqual(opener.return_value.open.call_args.args[0].full_url,ps.API+PLAYER+'?fullResult')
    def test_auto_retire_without_fabricating_crafts(self):
        before=self.d.report()
        r=self.select()
        auto={s['id'] for s in app.PLAN if s['profession']=='Scribing' and s['end']<=40}
        self.assertEqual(set(r['professionSync']['autoClosed']),auto)
        self.assertTrue(auto)
        for s in r['stages']:
            self.assertEqual(s['apiClosed'],s['id'] in auto)
        expected=sum(sum(i['total'] for i in s['materials']+s['ingredients']) for s in app.PLAN if s['id'] in auto)
        self.assertEqual(before['summary']['remaining']-r['summary']['remaining'],expected)
        self.assertEqual(r['summary']['loggedCrafts'],0)
        self.assertEqual(self.d.data['closed'],[])
        self.assertEqual(json.loads(self.path.read_text())['closed'],[])
        # The same level inside the next bracket closes nothing extra.
        r2=self.select(45)
        self.assertEqual(r2['summary']['remaining'],r['summary']['remaining'])
    def test_manual_and_api_no_double_count(self):
        self.d.action({'action':'log','stage':'scribing-1','count':1,'slots':0})
        ledger=copy.deepcopy(self.d.data['ledger'])
        r=self.select()
        self.assertEqual(self.d.data['ledger'],ledger)
        self.assertEqual(r['summary']['loggedCrafts'],1)
        with self.assertRaises(ValueError):self.d.action({'action':'log','stage':'scribing-1','count':1,'slots':0})
        with self.assertRaises(ValueError):self.d.action({'action':'close_stage','stage':'scribing-1','closed':False})
        r=self.d.action({'action':'profession_options','enabled':False,'autoRetire':False,'intervalSeconds':20})
        self.assertEqual(r['professionSync']['autoClosed'],[])
        self.assertEqual(r['summary']['base']-r['summary']['remaining'],2)
        self.assertEqual(self.d.data['ledger'],ledger)
    def test_early_no_late_deductions(self):
        self.d.action({'action':'preset','preset':'early'})
        r=self.select(117)
        auto=[s for s in app.PLAN if s['id'] in r['professionSync']['autoClosed']]
        self.assertTrue(auto)
        self.assertTrue(all(s['end']<=103 for s in auto))
        expected=sum(sum(i['total'] for i in s['materials']+s['ingredients']) for s in auto)
        self.assertEqual(r['summary']['base']-r['summary']['remaining'],expected)
    def test_custom_cart_no_retirement(self):
        self.select()
        cart=copy.deepcopy(app.FULL)
        cart['entries'][0]['requiredAmount']-=1
        r=self.d.action({'action':'import','cart':cart})
        self.assertFalse(r['professionSync']['cartSupported'])
        self.assertFalse(r['professionSync']['autoClosed'])
    def test_missing_and_stale_progress(self):
        self.select(47)
        p=fixture(40); del p['characters'][A]['professions']['tailoring']
        self.d._sync_fetch=lambda _:ps.normalize_profile(p)
        self.d._query(0,PLAYER)
        self.assertEqual(self.d.profession_report()['verifiedLevels']['scribing'],47)
        self.assertNotIn('tailoring',self.d.profession_report()['professions'])
        prev=self.d.report()
        def error(_):raise ps.ApiProblem('Transient API error',120)
        self.d._sync_fetch=error
        self.d._query(0,PLAYER)
        r=self.d.report()
        self.assertEqual(prev['summary']['remaining'],r['summary']['remaining'])
        self.assertTrue(r['professionSync']['lastKnown'])
        self.assertFalse(self.d._schedule(force=True))
    def test_character_isolation(self):
        self.select()
        self.d.action({'action':'log','stage':'cooking-1','count':1,'slots':0})
        with self.assertRaises(ValueError):self.d.action({'action':'profession_select','character':B})
        self.assertEqual(self.d.profession_report()['selectedCharacter'],A)
    def test_poll_interval_and_persistence(self):
        self.d._sync_fetch=lambda _:ps.normalize_profile(fixture())
        self.assertTrue(self.d._schedule())
        for _ in range(100):
            if not self.d._sync_busy:break
            time.sleep(.01)
        self.assertFalse(self.d._sync_busy)
        self.assertFalse(self.d._schedule())
        self.assertFalse(self.d._schedule(force=True))
        self.select()
        d2=ps.SyncedDashboard(self.path)
        self.assertEqual(d2.profession_report()['selectedCharacter'],A)
        self.assertEqual(d2.profession_report()['intervalSeconds'],20)
    def test_http_additive(self):
        original=(app.ROOT/'web/index.html').read_bytes()
        server=app.ThreadingHTTPServer(('127.0.0.1',0),ps.SyncedHandler)
        server.dashboard=self.d
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            base='http://127.0.0.1:'+str(server.server_address[1])
            with urlopen(base+'/') as f:
                self.assertIn(b'/profession-sync.js',f.read())
            for path in ('/profession-sync.js','/profession-sync.css','/api/state','/api/professions'):
                with urlopen(base+path) as f:self.assertEqual(f.status,200)
            payload=json.dumps({'action':'profession_options','enabled':False,'autoRetire':False,'intervalSeconds':20}).encode()
            with urlopen(Request(base+'/api/action',data=payload,headers={'Content-Type':'application/json'})) as f:
                self.assertFalse(json.load(f)['professionSync']['enabled'])
            self.assertEqual((app.ROOT/'web/index.html').read_bytes(),original)
        finally:
            server.shutdown();server.server_close();worker.join(2)

if __name__=='__main__':unittest.main()
