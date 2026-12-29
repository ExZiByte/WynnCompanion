import json
import pathlib
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import Mock, patch

import completion_tracker as ct
import profession_sync as ps
import server as app
from test_account_sync import A, B, P, P2

def payload():
    return {'username':'Fixture','uuid':P,'activeCharacter':A,'characters':{
        A:{'type':'ASSASSIN','reskin':'NINJA','nickname':'Main','level':106,
           'professions':{'scribing':{'level':39,'xpPercent':22}},
           'contentCompletion':1860,'discoveries':120,'caves':43,'worldEvents':0,'lootruns':1,
           'quests':['A Journey Beyond','Taproot','Taproot'],
           'dungeons':{'total':4,'list':{'Decrepit Sewers':3,'Lost Sanctuary':1}},
           'raids':{'total':1,'list':{'Nest of the Grootslangs':1}},
           'timeTrials':{'total':1,'list':{'Hazardous Hike':{'medals':2,'bestTime':98200}}},
           'restrictions':{'characterDataAccess':False,'characterBuildAccess':True}},
        B:{'type':'MAGE','level':1,'quests':[],'discoveries':0,
           'dungeons':{'total':0,'list':{}},'raids':None,'removedStat':['caves'],'caves':0,
           'worldEvents':False,'lootruns':-1}}}

class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=pathlib.Path(self.temp.name)/'state.json'
        self.d=ct.CompletionDashboard(self.path)
        self.d.background_media.success=Mock()
        self.d._sync().update(player=P,enabled=True,selectedCharacter=A)
        # All test data comes through the original fullResult normalizer.
        self.d._sync_fetch=Mock(side_effect=lambda player:ps.normalize_profile(payload()))
        self.d._quest_fetch=Mock(return_value=303)

    def tearDown(self):
        self.temp.cleanup()

    def wait_metadata(self):
        end=time.monotonic()+1
        while self.d._quest_busy and time.monotonic()<end:
            time.sleep(.005)
        self.assertFalse(self.d._quest_busy)

    def test_single_fetch_and_no_persistence(self):
        self.d._query(0,P)
        self.d._sync_fetch.assert_called_once_with(P)
        self.d.background_media.success.assert_called_once()
        r=self.d.completion_report()
        self.wait_metadata()
        r=self.d.completion_report()
        self.assertEqual(r['questTotal'],303)
        self.assertEqual(r['status'],'ready')
        self.assertEqual(len(r['characters']),2)
        c=r['characters'][0]
        self.assertEqual(c['quests'],['A Journey Beyond','Taproot'])
        self.assertEqual(c['contentCompletion'],1860)
        self.assertEqual(c['dungeons']['total'],4)
        self.assertEqual(c['raids']['list'][0]['count'],1)
        self.assertEqual(c['timeTrials']['list'][0]['bestTime'],98200)
        self.assertEqual(c['worldEvents'],0)
        self.assertEqual(r['characters'][1]['quests'],[])
        self.assertIsNone(r['characters'][1]['caves'])
        self.assertIsNone(r['characters'][1]['raids'])
        self.assertIsNone(r['characters'][1]['worldEvents'])
        self.assertIsNone(r['characters'][1]['lootruns'])
        self.assertEqual(self.d._sync()['selectedCharacter'],A)
        self.assertEqual(self.d._sync()['profile']['characters'][A]['professions']['scribing']['level'],39)
        self.assertNotIn('quests',self.path.read_text())
        self.assertNotIn('characters',self.d.report()['completionTracker'])
        for _ in range(4):self.d.completion_report()
        self.d._quest_fetch.assert_called_once()
        self.d._sync_fetch.assert_called_once_with(P)

    def test_restrictions_and_change(self):
        raw=payload()
        raw['characters'][A]['restrictions']['characterDataAccess']=True
        snapshot=ct.normalize_completion(raw,ct._base_normalize(raw))
        self.assertTrue(snapshot[A]['restricted'])
        for k in ('quests','dungeons','raids','timeTrials','discoveries','contentCompletion'):
            self.assertIsNone(snapshot[A][k])
        self.d._query(0,P)
        self.d._sync_fetch.side_effect=ps.ApiProblem('Access denied',120)
        self.d._query(0,P)
        self.assertFalse(self.d.completion_report()['available'])
        self.assertEqual(self.d.completion_report()['characters'],[])
        self.d._sync_fetch.side_effect=lambda player:ps.normalize_profile(payload())
        self.d._query(0,P)
        self.d._sync_generation+=1
        self.d._sync()['player']=P2
        self.assertFalse(self.d.completion_report()['available'])
        self.d._query(0,P)  # late response of old profile
        self.assertEqual(self.d.completion_report()['characters'],[])
        self.assertEqual(self.d.completion_report()['player'],P2)

    def test_api_request_and_http_routes(self):
        response=Mock()
        response.__enter__=Mock(return_value=response)
        response.__exit__=Mock(return_value=False)
        response.read.return_value=json.dumps(payload()).encode()
        opener=Mock()
        opener.open.return_value=response
        self.d._sync_fetch=ps.fetch_profile
        with patch.object(ps,'build_opener',return_value=opener):
            self.d._query(0,P)
        opener.open.assert_called_once()
        self.assertTrue(opener.open.call_args.args[0].full_url.endswith('?fullResult'))
        self.assertTrue(self.d.completion_report()['available'])
        self.wait_metadata()
        server=app.ThreadingHTTPServer(('127.0.0.1',0),ct.CompletionHandler);server.dashboard=self.d
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            base='http://127.0.0.1:'+str(server.server_address[1])
            with urlopen(base+'/') as f:
                html=f.read()
                for asset in (b'completion-tracker.js',b'completion-tracker.css',b'profile-header.js',b'account-sync.js',b'navigation.js',b'stack-tooltip.js',b'app.js'):
                    self.assertIn(asset,html)
            with urlopen(base+'/api/completion') as f:
                self.assertEqual(json.load(f)['characters'][0]['quests'],['A Journey Beyond','Taproot'])
            with urlopen(base+'/api/state') as f:
                state=json.load(f)
                self.assertTrue(state['completionTracker']['available'])
                self.assertIn('backgroundMedia',state)
                self.assertIn('nextSyncInMs',state['professionSync'])
            with urlopen(base+'/account-sync.js') as f:self.assertIn(b'WynnStackTooltip',f.read())
            for asset in ('completion-tracker.js','completion-tracker.css'):
                with urlopen(base+'/'+asset) as f:self.assertTrue(f.read())
            with self.assertRaises(HTTPError) as err:
                urlopen(Request(base+'/api/completion',headers={'Origin':'https://example.org'}))
            self.assertEqual(err.exception.code,403)
        finally:
            server.shutdown();server.server_close();worker.join(2)

    def test_metadata_failure_keeps_counts(self):
        self.d._quest_fetch.side_effect=OSError('offline')
        self.d._query(0,P)
        self.d.completion_report();self.wait_metadata()
        r=self.d.completion_report()
        self.assertIsNone(r['questTotal'])
        self.assertEqual(r['characters'][0]['discoveries'],120)
        self.d._quest_fetch.assert_called_once()

if __name__=='__main__':unittest.main()
