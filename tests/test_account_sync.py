"""Run from the combined app directory: python3 -m unittest discover -s tests -p test_account_sync.py."""
import copy
import json
import pathlib
import tempfile
import threading
import unittest
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from unittest.mock import patch
import server as app
import profession_sync as ps
import account_sync as ac

A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'
C='33333333-3333-4333-8333-333333333333'
P='44444444-4444-4444-8444-444444444444'
P2='55555555-5555-4555-8555-555555555555'
KEY='MATERIAL:1:gudgeon_oil'

def profile(a=1,b=1,player=P):
    def char(level):
        return {'type':'MAGE','level':30,'professions':{x:{'level':level,'xpPercent':22.5} for x in ps.PROFESSIONS}}
    return ps.normalize_profile({'username':'Fixture','uuid':player,'activeCharacter':A,'characters':{A:char(a),B:char(b),C:{'type':'ARCHER','level':8}}})

class AccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=pathlib.Path(self.tmp.name)/'state.json';self.d=ac.AccountDashboard(self.path)
        self.d._sync().update(player=P,profile=profile(),selectedCharacter=A,boundCharacter=A,lastSuccess=1000)
        self.d._verified_from_selected()
    def tearDown(self):self.tmp.cleanup()
    def action(self,kind,**kw):
        return self.d.account_action({'account':P,'action':kind,**kw})
    def row(self,r,key=KEY):return next(x for x in r['rows'] if x['key']==key)
    def test_two_fresh_chars_and_shared_bank_once(self):
        self.d.data['lastCounts'][KEY]={'inventory':2,'accountBank':3,'characterBank':1,'miscBucket':1,'total':7}
        r=self.d.account_report()
        self.assertEqual(set(r['selected']),{A,B})
        self.assertEqual(r['summary']['required'],2*sum(x['base'] for x in ac.ITEMS))
        x=self.row(r);self.assertEqual(x['required'],20);self.assertEqual(x['onHand'],7);self.assertEqual(x['needed'],13)
        self.assertEqual(x['sharedBank'],3)
        self.assertEqual({p['character']:p['required'] for p in x['breakdown']},{A:10,B:10})
        self.d.data['manual'][KEY]=500
        self.assertEqual(self.row(self.d.account_report())['onHand'],7) # legacy override not multiplied or treated as account stock
        r=self.action('stock',key=KEY,value=5);self.assertEqual(self.row(r)['needed'],15)
        self.assertEqual(self.row(self.action('use_live',key=KEY))['needed'],13)
    def test_api_levels_and_partial_bracket(self):
        self.d._sync()['profile']=profile(9,10);self.d._verified_from_selected()
        x=self.row(self.d.account_report());self.assertEqual(x['required'],10)
        self.assertEqual(x['breakdown'],[{'character':A,'required':10}])
        # An older API response must not re-add retired stages.
        self.d._sync()['profile']=profile(1,1);self.d._verified_from_selected()
        self.assertEqual(self.row(self.d.account_report())['required'],10)
    def test_primary_history_and_isolated_char_logs(self):
        self.d.action({'action':'log','stage':'scribing-1','count':1,'slots':0})
        legacy=copy.deepcopy(self.d.data['ledger'])
        self.assertEqual(self.row(self.d.account_report())['required'],19)
        r=self.action('log',character=B,stage='scribing-1',count=2,slots=0,detail=B)
        self.assertEqual(self.row(r)['required'],17)
        self.assertEqual(len(r['detail']['ledger']),1)
        self.assertEqual(self.d.data['ledger'],legacy)
        with self.assertRaises(ValueError):self.action('log',character=A,stage='scribing-1',count=1,slots=0)
        with self.assertRaises(ValueError):self.d.action({'action':'profession_select','character':B})
        log=r['detail']['ledger'][0]['id']
        self.assertEqual(self.row(self.action('close',character=B,stage='scribing-1',closed=True))['required'],15)
        self.assertEqual(self.row(self.action('close',character=B,stage='scribing-1',closed=False))['required'],17)
        self.assertEqual(self.row(self.action('undo',character=B,id=log))['required'],19)
        self.assertEqual(self.d.data['ledger'],legacy)
    def test_selection_and_persistence(self):
        self.action('select',selected=[B,B])
        self.action('log',character=B,stage='scribing-1',count=1,slots=0)
        self.action('stock',key=KEY,value=2)
        other=ac.AccountDashboard(self.path)
        r=other.account_report(B)
        self.assertEqual(r['selected'],[B]);self.assertEqual(self.row(r)['required'],9);self.assertEqual(self.row(r)['onHand'],2)
        self.assertEqual(r['detail']['ledger'][0]['count'],1)
        self.assertEqual(self.action('select',selected=[])['summary']['required'],0)
        with self.assertRaises(ValueError):self.action('select',selected=[C])
    def test_account_isolation_and_missing_professions(self):
        self.action('log',character=B,stage='scribing-1',count=1,slots=0)
        self.action('stock',key=KEY,value=11)
        self.d._sync().update(player=P2,profile=profile(player=P2),selectedCharacter='',boundCharacter='')
        self.d._verified_from_selected()
        x=self.row(self.d.account_report());self.assertEqual(x['required'],20);self.assertEqual(x['onHand'],0)
        with self.assertRaises(ValueError):self.action('select',selected=[B])
        self.d._sync().update(player=P,profile=profile(),selectedCharacter=A,boundCharacter=A)
        self.assertEqual(self.row(self.d.account_report())['required'],19)
        self.assertEqual(self.row(self.d.account_report())['onHand'],11)
    def test_legacy_report_unchanged_and_http(self):
        pre=self.d.report()
        with patch.object(self.d,'_sync_fetch',side_effect=AssertionError('Unexpected API request')):
            self.d.account_report(B)
            self.action('select',selected=[A,B])
        self.assertEqual(pre['rows'],self.d.report()['rows'])
        self.assertEqual(pre['ledger'],self.d.report()['ledger'])
        server=app.ThreadingHTTPServer(('127.0.0.1',0),ac.AccountHandler);server.dashboard=self.d
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            base='http://127.0.0.1:'+str(server.server_address[1])
            with urlopen(base+'/') as f:
                html=f.read();self.assertIn(b'/account-sync.js',html);self.assertIn(b'/navigation.js',html);self.assertIn(b'/profession-sync.js',html)
            with urlopen(base+'/navigation.js') as f:self.assertIn(b'wynn-account-beacon',f.read())
            with urlopen(base+'/api/account?character='+B) as f:self.assertEqual(json.load(f)['detail']['character'],B)
            with urlopen(base+'/api/state') as f:self.assertEqual(json.load(f)['rows'],pre['rows'])
            with urlopen(base+'/account-sync.js') as f:self.assertEqual(f.status,200)
            payload=json.dumps({'account':P,'action':'select','selected':[B]}).encode()
            with urlopen(Request(base+'/api/account',data=payload,headers={'Content-Type':'application/json'})) as f:self.assertEqual(json.load(f)['selected'],[B])
            with self.assertRaises(HTTPError):
                urlopen(Request(base+'/api/account',data=payload,headers={'Content-Type':'application/json','Origin':'https://example.com'}))
        finally:
            server.shutdown();server.server_close();worker.join(2)
if __name__=='__main__':unittest.main()
