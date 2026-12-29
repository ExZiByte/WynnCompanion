import base64
import json
import pathlib
import struct
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen
from unittest.mock import Mock, patch

import profile_header as ph
import profile_media as pm
import profession_sync as ps
import server as app
from test_account_sync import A, B, P, P2, profile

PNG=b'\x89PNG\r\n\x1a\n'+struct.pack('>I',13)+b'IHDR'+struct.pack('>II',64,64)+b'fixture'
ZIP='https://example.test/folder/sample-folder-id'
API='https://example.test/api/server/folder/sample-folder-id'
def zip_page(entries,pages=1):
    return json.dumps({'folder':{'public':True},'page':entries,'pages':pages,'total':len(entries)}).encode()
def item(name,**kw):
    return dict({'name':name,'type':'image/png','size':42,'password':False},**kw)
class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name)
        self.config=self.root/'background-media.json'
    def tearDown(self):self.tmp.cleanup()
    def config_at(self,url=ZIP,enabled=True):
        self.config.write_text(json.dumps({'enabled':enabled,'feeds':[url]}))
    def test_zipline_listing_and_pagination(self):
        self.config_at()
        feed=pm.config_feeds(self.config)[0]
        self.assertEqual(feed['url'],API)
        self.assertEqual(feed['directory'],'https://example.test/raw/')
        self.assertEqual(feed['auth'],'')
        first=zip_page([item('One.png'),item('secret.png',password=True),item('../unsafe.png'),item('run.exe',type='application/octet-stream'),item('huge.png',size=pm.MAX_IMAGE+1),item('readme.png',type='text/html')],2)
        second=zip_page([item('One.png'),item('Two with space.png'),item('https://evil.test/x.png')],2)
        fetch=Mock(side_effect=[first,second])
        self.assertEqual(pm.fetch_names(feed,fetch,time.monotonic()+60),['One.png','Two with space.png'])
        self.assertEqual(fetch.call_args_list[0].args[0],API+'?page=1&perpage=50')
        self.assertEqual(fetch.call_args_list[1].args[0],API+'?page=2&perpage=50')
        self.assertEqual(pm.list_names(zip_page([],0),'zipline'),[])
        with self.assertRaises(ValueError):pm.list_names({'folder':{'public':False},'page':[item('a.png')]},'zipline')
        self.config_at('http://example.com/folder/abc')
        self.assertEqual(pm.config_feeds(self.config),[])
        self.config_at('https://example.com/images/',False)
        self.assertEqual(pm.config_feeds(self.config),[])
        self.config_at('https://example.com/images/')
        self.assertEqual(pm.config_feeds(self.config)[0]['kind'],'static')
        self.assertEqual(pm.list_names(b'{"images":["a.png","../bad.png","a.png","b.webp","x.js"]}'),['a.png','b.webp'])
    def test_nat100_only_and_media_expiry(self):
        m=pm.BackgroundMedia(self.config)
        m.rng=Mock()
        m.fetch=Mock(side_effect=[zip_page([item('one.png'),item('second image.png')]),PNG])
        self.assertFalse(m.success(120));m.rng.randint.assert_not_called()
        self.config_at();m.rng.randint.return_value=99
        self.assertFalse(m.success(120));m.fetch.assert_not_called();m.rng.choice.assert_not_called()
        m.rng.randint.return_value=100;m.rng.choice.side_effect=lambda x:x[1]
        class Immediate:
            def __init__(self,target,args,**kw):self.target=target;self.args=args
            def start(self):self.target(*self.args)
        with patch.object(pm.threading,'Thread',Immediate):self.assertTrue(m.success(120))
        self.assertEqual(m.fetch.call_count,2)
        self.assertEqual(m.fetch.call_args.args[0],'https://example.test/raw/second%20image.png')
        self.assertEqual(m.rng.randint.call_args.args,(1,100))
        self.assertEqual(m.rng.choice.call_count,1)
        status=m.status();self.assertTrue(status['active']);self.assertTrue(119000<status['remainingMs']<=120000)
        self.assertEqual(m.image(status['id']),(PNG,'image/png'))
        self.assertIsNone(m.image('wrong'))
        m.deadline=time.monotonic()-1
        self.assertEqual(m.status(),{'active':False});self.assertIsNone(m.image(status['id']))
        m.fetch=Mock(side_effect=OSError('offline'))
        with patch.object(pm.threading,'Thread',Immediate):m.success(120)
        self.assertEqual(m.status(),{'active':False});self.assertFalse(m.busy)
    def test_skin_cache_and_official_url(self):
        c=ph.SkinCache()
        def packet(url):
            return json.dumps({'id':P.replace('-',''),'properties':[{'name':'textures','value':base64.b64encode(json.dumps({'textures':{'SKIN':{'url':url}}}).encode()).decode()}]}).encode()
        c.fetch=Mock(side_effect=[packet('http://textures.minecraft.net/texture/'+'a'*64),PNG])
        self.assertEqual(c.get(P),PNG);self.assertEqual(c.get(P),PNG)
        self.assertEqual(c.fetch.call_count,2)
        self.assertEqual(c.fetch.call_args.args[0],'https://textures.minecraft.net/texture/'+'a'*64)
        c.fetch=Mock(return_value=packet('https://evil.test/texture/'+'a'*64))
        self.assertIsNone(c.get(P2));self.assertIsNone(c.get(P2));self.assertEqual(c.fetch.call_count,1)
        with self.assertRaises(ValueError):ph.skin_url(json.loads(packet('https://evil.test/texture/'+'a'*64)))
    def test_roll_once_for_success_not_errors_or_stale(self):
        d=ph.ProfileDashboard(self.root/'state.json')
        d._sync().update(player=P,enabled=True,intervalSeconds=120,profile=profile(),selectedCharacter=A,boundCharacter=A)
        d._sync_fetch=Mock(return_value=profile())
        d.background_media.success=Mock()
        d._query(0,P);d.background_media.success.assert_called_once_with(120)
        d._sync_fetch=Mock(side_effect=ps.ApiProblem('offline',60))
        d._query(0,P);self.assertEqual(d.background_media.success.call_count,1)
        d._sync_fetch=Mock(return_value=profile())
        d._sync_generation=1;d._query(0,P);self.assertEqual(d.background_media.success.call_count,1)
        self.assertEqual(d.report()['backgroundMedia'],{'active':False})
    def test_http_assets_previous_routes_and_skin_permissions(self):
        d=ph.ProfileDashboard(self.root/'state.json')
        d._sync().update(player=P,profile=profile(),selectedCharacter=A,boundCharacter=A,enabled=False)
        d.skins.get=Mock(return_value=PNG)
        self.assertIsNone(d.skin_for(P2));d.skins.get.assert_not_called()
        d.background_media.event='a'*32;d.background_media.bytes=PNG;d.background_media.mime='image/png';d.background_media.deadline=time.monotonic()+120
        server=app.ThreadingHTTPServer(('127.0.0.1',0),ph.ProfileHandler);server.dashboard=d
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            base='http://127.0.0.1:'+str(server.server_address[1])
            with urlopen(base+'/') as f:
                html=f.read()
                for name in (b'profile-header.js',b'profile-header.css',b'account-sync.js',b'profession-sync.js',b'navigation.js'):self.assertIn(name,html)
            for path in ('/profile-header.js','/profile-header.css','/api/account','/api/state'):
                with urlopen(base+path) as f:self.assertEqual(f.status,200)
            with urlopen(base+'/api/profile-skin?uuid='+P) as f:self.assertEqual(f.read(),PNG)
            with self.assertRaises(HTTPError):urlopen(base+'/api/profile-skin?uuid='+P2)
            with urlopen(base+'/api/profile-background?id='+'a'*32) as f:self.assertEqual(f.read(),PNG)
            with self.assertRaises(HTTPError):urlopen(base+'/api/profile-background?id=wrong')
        finally:server.shutdown();server.server_close();worker.join(2)
if __name__=='__main__':unittest.main()
