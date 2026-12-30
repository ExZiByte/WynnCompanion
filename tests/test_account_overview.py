import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import account_overview as ao
import completion_tracker as ct
import dashboard_features as features
import profession_sync as ps
import server as app

Dashboard,Handler=features.extend(ct.CompletionDashboard,ct.CompletionHandler)
OWNER='aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa'
OTHER='bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb'
A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'

def profile(active=A,owner=OWNER):
    return ps.normalize_profile({'uuid':owner,'username':'JerseyFixture','activeCharacter':active,'characters':{
        A:{'type':'MAGE','level':105,'professions':{**{k:{'level':117,'xpPercent':0} for k in ps.PROFESSIONS},'mining':{'level':60}}},
        B:{'type':'ARCHER','level':40,'professions':{'cooking':{'level':40}}}}})

def snapshot(n=5,bank=True,incomplete=False,stamp=None):
    return {'schemaVersion':1,'timestamp':stamp if stamp is not None else ao.now_ms(),'status':'live','pollIntervalMs':15000,
            'bankCacheAvailable':bank,'bankCachePossiblyIncomplete':incomplete,'includeBankCounts':bank,
            'entries':[{'id':'oak_paper','displayName':'Oak Paper','type':'MATERIAL','materialTier':1,
                        'requiredAmount':100,'inventory':n,'accountBank':12,'characterBank':7,'miscBucket':2,'total':n+21},
                       {'id':'fixture_dust','displayName':'Fixture Dust','type':'INGREDIENT','materialTier':0,
                        'requiredAmount':10,'inventory':0,'accountBank':0,'characterBank':0,'miscBucket':0,'total':0}]}

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.d=Dashboard(self.root/'state.json')
        self.game=self.root/'instance'
        self.d.connect(str(self.game))
        self.live=app.instance_paths(str(self.game))[0]
        self.sync()
    def tearDown(self):self.tmp.cleanup()
    def sync(self,active=A,owner=OWNER):
        self.d._sync().update({'player':'JerseyFixture','profile':profile(active,owner),'lastSuccess':ao.now_ms(),'enabled':True,'error':'','selectedCharacter':B})
    def write(self,doc):app.atomic_json(self.live,doc)
    def capture(self,cid=A,owner=OWNER):
        return self.d.overview.capture({'character':cid,'playerUuid':owner,'timestamp':app.read_json(self.live)['timestamp'],'confirm':True})
    def test_overview_two_chars_no_bank_duplication(self):
        self.write(snapshot());r=self.d.overview.report()
        self.assertEqual(len(r['characters']),2)
        self.assertEqual(r['characters'][0]['craftingUnlocked'],8)
        self.assertEqual(r['characters'][0]['gathering']['mining']['level'],60)
        self.assertIsNone(r['characters'][1]['craftingUnlocked'])
        self.assertEqual(r['current']['inventory'],5)
        self.assertIsNone(r['shared'])
        self.assertIsNone(r['characters'][0]['inventory'])
        with self.assertRaises(ValueError):self.capture(B)
        self.capture()
        self.sync(B)
        self.write(snapshot(25,incomplete=True))
        self.capture(B)
        r=self.d.overview.report()
        self.assertEqual([c['inventory']['inventory'] for c in r['characters']],[5,25])
        self.assertEqual(r['shared']['accountBank'],12)
        self.assertEqual(r['unassignedBank']['characterBank'],7)
        self.assertTrue(r['shared']['bankIncomplete'])
        self.assertEqual(len([l for l in r['locations'] if l['id']=='shared']),1)
        self.assertEqual(len([l for l in r['locations'] if l['id']=='bank-cache']),1)
        self.assertNotIn(A+':bank',[l['id'] for l in r['locations']])
        restarted=Dashboard(self.d.path);restarted.connect(str(self.game));restarted._sync().update(self.d._sync())
        self.assertEqual(restarted.overview.report()['characters'][0]['inventory']['inventory'],5)
        self.sync(B,OTHER)
        self.assertIsNone(self.d.overview.report()['shared'])
        self.assertIsNone(self.d.overview.report()['characters'][0]['inventory'])
    def test_capture_controls_missing_cache_stale_and_changed(self):
        self.write(snapshot(stamp=ao.now_ms()-100000))
        self.assertIsNone(self.d.overview.report()['current'])
        with self.assertRaises(ValueError):self.capture()
        self.write(snapshot())
        raw=app.read_json(self.live);raw['entries'][0]['total']+=1;self.write(raw)
        self.assertIsNone(self.d.overview.report()['current'])
        self.write(snapshot())
        with self.assertRaises(ValueError):
            self.d.overview.capture({'character':A,'playerUuid':OWNER,'timestamp':0,'confirm':True})
        self.capture()
        self.write(snapshot(9,bank=False))
        self.capture()
        r=self.d.overview.report()
        self.assertEqual(r['characters'][0]['inventory']['inventory'],9)
        self.assertIsNone(r['current']['accountBank'])
        self.assertEqual(r['shared']['accountBank'],12)
        self.d._sync()['error']='API unavailable'
        self.assertTrue(self.d.overview.report()['captureReason'])
        with self.assertRaises(ValueError):self.capture()
    def test_http_routes_and_auth(self):
        self.write(snapshot())
        srv=app.ThreadingHTTPServer(('127.0.0.1',0),Handler);srv.dashboard=self.d
        t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
        base='http://127.0.0.1:'+str(srv.server_address[1])
        try:
            with urlopen(base+'/') as r:self.assertIn(b'account-overview.js',r.read())
            for path in ['/account-overview.js','/account-overview.css']:
                with urlopen(base+path) as r:self.assertTrue(r.read())
            with urlopen(base+'/api/account-overview') as r:report=json.load(r)
            payload=json.dumps({'character':A,'playerUuid':OWNER,'timestamp':report['current']['timestamp'],'confirm':True}).encode()
            headers={'Content-Type':'application/json'}
            with self.assertRaises(HTTPError) as cm:
                urlopen(Request(base+'/api/account-overview/capture',data=payload,headers={**headers,'Origin':'https://not-local.example'}))
            self.assertEqual(cm.exception.code,403)
            with urlopen(Request(base+'/api/account-overview/capture',data=payload,headers=headers)) as r:self.assertEqual(json.load(r)['character'],A)
        finally:srv.shutdown();srv.server_close();t.join(2)
if __name__=='__main__':unittest.main()
