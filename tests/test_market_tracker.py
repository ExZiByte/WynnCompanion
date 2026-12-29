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
from unittest.mock import Mock,patch

import server as app
import completion_tracker as ct
from dashboard_features import extend
import market_tracker as mt

Dashboard,Handler=mt.extend(*extend(ct.CompletionDashboard,ct.CompletionHandler))
KEY='fixture-only-key-not-real'
def response(data):
    r=Mock()
    r.__enter__=Mock(return_value=r);r.__exit__=Mock(return_value=False)
    r.read.return_value=json.dumps(data).encode()
    return r

MARKET={'data':[{'name':'Oak Wood','amount':64,'listing_price':16,'tier':1,'item_type':'Material','timestamp':'2026-12-29T12:00:00Z'}],
        'pagination':{'page':1,'page_size':50,'total_items':1,'total_pages':1}}
def contract(**kw):
    return {'action':'add','name':'Oak Wood','type':'MATERIAL','tier':1,'source':'direct','buyer':'Nate',
            'quantity':128,'unitPrice':32,'rate':8,'validMinutes':0,**kw}

class MarketTests(unittest.TestCase):
    def test_api_auth_cache_and_no_key_echo(self):
        with tempfile.TemporaryDirectory() as td:
            path=pathlib.Path(td)/'wynnventory-key.json'
            client=mt.MarketAPI(path);opener=Mock()
            opener.open.return_value=response({'data':{'status':'ok','version':'v2'}})
            with patch.object(mt,'build_opener',return_value=opener):
                s=client.auth({'action':'save','key':KEY})
                self.assertTrue(s['authenticated'])
                self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
                self.assertNotIn(KEY,json.dumps(s))
                self.assertEqual(opener.open.call_args.args[0].get_header('X-api-key'),KEY)
                self.assertEqual(opener.open.call_args.args[0].full_url,mt.BASE+'status')
                opener.open.return_value=response(MARKET);client._next=0
                r=client.listings('Oak & Wood',1,1,'timestamp_desc',120)
                self.assertEqual(r['rows'][0]['listingPrice'],16)
                self.assertEqual(r['rows'][0]['amount'],64)
                self.assertNotIn('buy',r['source'].lower())
                self.assertIn('item_name=Oak+%26+Wood',opener.open.call_args.args[0].full_url)
                count=opener.open.call_count
                self.assertTrue(client.listings('Oak & Wood',1,1,'timestamp_desc',120)['cached'])
                self.assertEqual(count,opener.open.call_count)
                client._next=0;client._cache.clear()
                opener.open.side_effect=HTTPError(mt.BASE,429,'Rate limited',{'Retry-After':'120'},None)
                with self.assertRaisesRegex(ValueError,'rate limit'):client.listings('Oak',1,1,'timestamp_desc',120)
                self.assertGreater(client.status()['cooldownSeconds'],0)
                self.assertNotIn(KEY,json.dumps(client.status()))
                client.auth({'action':'remove'})
                self.assertFalse(path.exists())
    def test_rejected_key_and_stale_cache(self):
        with tempfile.TemporaryDirectory() as td:
            client=mt.MarketAPI(pathlib.Path(td)/'wynnventory-key.json')
            with patch.object(client,'_get',return_value={'data':{'status':'ok','version':'v2'}}):
                client.auth({'action':'save','key':KEY})
            client._next=0
            with patch.object(client,'_get',side_effect=ValueError('Rejected')):
                with self.assertRaises(ValueError):client.auth({'action':'save','key':'invalid-fixture'})
            self.assertEqual(json.loads(client.path.read_text())['key'],KEY)
            client._next=0
            with patch.object(client,'_get',return_value=MARKET):client.listings('',0,1,'timestamp_desc',120)
            client._next=0
            client._cache[('',0,1,'timestamp_desc')]=(time.monotonic()-500,client._cache[('',0,1,'timestamp_desc')][1])
            with patch.object(client,'_get',side_effect=ValueError('Could not reach Wynnventory.')):
                self.assertTrue(client.listings('',0,1,'timestamp_desc',120)['stale'])
            client._next=0
            with patch.object(client,'_get',side_effect=ValueError('Wynnventory returned HTTP 401.')):
                with self.assertRaises(ValueError):client.listings('',0,1,'timestamp_desc',120)
            self.assertFalse(client._cache);self.assertFalse(client.status()['authenticated'])
    def test_contract_counts_partial_delivery_expiry_and_persistence(self):
        with tempfile.TemporaryDirectory() as td:
            d=app.Dashboard(pathlib.Path(td)/'state.json');board=mt.Board(d)
            r=board.action(contract());c=r['contracts'][0];cid=c['id']
            self.assertEqual(r['summary']['potentialPayout'],4096)
            self.assertEqual(c['estimatedHourly'],15360)
            self.assertEqual(c['estimatedMinutes'],16)
            self.assertIsNone(c['stock'])
            self.assertTrue(c['navKey'])
            d.data['lastCounts'][c['key']]={'total':50}
            self.assertEqual(board.report()['contracts'][0]['stock'],50)
            r=board.action({'action':'progress','id':cid,'gathered':64,'rate':8})
            self.assertEqual(r['contracts'][0]['needed'],64)
            r=board.action({'action':'deliver','id':cid,'quantity':64,'paid':2000,'minutes':8})
            self.assertEqual(r['summary']['earnings'],2000)
            self.assertEqual(r['contracts'][0]['remaining'],64)
            self.assertEqual(r['contracts'][0]['gathered'],0)
            self.assertEqual(r['summary']['professions']['Woodcutting']['hourly'],15000)
            with self.assertRaises(ValueError):board.action({'action':'deliver','id':cid,'quantity':65,'paid':0})
            with self.assertRaises(ValueError):board.action({'action':'delete','id':cid})
            r=board.action(contract(source='observed',buyer='',validMinutes=30,tier=3))
            c=r['contracts'][-1];self.assertEqual(c['tier'],3);self.assertIn(':3:',c['key']);self.assertIn(':1:',c['navKey'])
            self.assertIsNone(c['stock']) # never reuse tier 1 stock for tier 3
            with patch.object(mt,'now_ms',return_value=c['expiresAt']+1):
                self.assertFalse(board.report()['contracts'][-1]['active'])
                with self.assertRaisesRegex(ValueError,'expired'):board.action({'action':'deliver','id':c['id'],'quantity':1,'paid':32})
                self.assertTrue(board.action({'action':'verify','id':c['id'],'validMinutes':30})['contracts'][-1]['active'])
            r=mt.Board(app.Dashboard(d.path)).report()
            self.assertEqual(r['summary']['earnings'],2000)
            self.assertEqual(len(r['contracts']),2)
    def test_http_privacy_and_assets(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'WYNN_COMPANION_CONFIG_DIR':td}):
            d=Dashboard(pathlib.Path(td)/'state.json')
            server=app.ThreadingHTTPServer(('127.0.0.1',0),Handler);server.dashboard=d
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base='http://127.0.0.1:'+str(server.server_address[1])
            def get(path):
                with urlopen(base+path) as r:return json.load(r)
            def post(path,p,origin=None):
                headers={'Content-Type':'application/json'}
                if origin:headers['Origin']=origin
                with urlopen(Request(base+path,data=json.dumps(p).encode(),headers=headers)) as r:return json.load(r)
            try:
                with urlopen(base+'/') as r:
                    html=r.read();self.assertIn(b'market-tracker.js',html);self.assertIn(b'world-events.js',html)
                with patch.object(d.market_api,'_get',return_value={'data':{'status':'ok','version':'v2'}}):
                    self.assertTrue(post('/api/market/auth',{'action':'save','key':KEY})['authenticated'])
                self.assertNotIn(KEY,json.dumps(get('/api/market/auth')))
                r=post('/api/market/board',contract())
                self.assertEqual(r['summary']['active'],1)
                self.assertNotIn(KEY,d.path.read_text())
                self.assertNotIn(KEY,json.dumps(get('/api/state')))
                with self.assertRaises(HTTPError) as err:post('/api/market/auth',{'action':'remove'},'https://bad.example')
                self.assertEqual(err.exception.code,403)
                d.market_api._next=0
                with patch.object(d.market_api,'_get',return_value=MARKET):
                    self.assertEqual(get('/api/market/listings?name=Oak&tier=1&page=1')['rows'][0]['name'],'Oak Wood')
                with self.assertRaises(HTTPError):post('/api/market/board',contract(source='observed',validMinutes=0))
                post('/api/market/auth',{'action':'remove'})
                self.assertFalse((pathlib.Path(td)/'wynnventory-key.json').exists())
            finally:server.shutdown();server.server_close();thread.join(2)
if __name__=='__main__':unittest.main()
