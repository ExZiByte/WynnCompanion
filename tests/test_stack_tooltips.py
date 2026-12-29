import pathlib
import tempfile
import json
import threading
import unittest
from urllib.request import urlopen
import server as app
import stack_tooltips as st
import profile_header as ph
from test_account_sync import A,P,profile

class StackHoverTests(unittest.TestCase):
    def test_config(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/'stack-sizes.json'
            self.assertEqual(st.config(p), {'default':64,'types':{},'items':{}})
            p.write_text(json.dumps({'default':32,'types':{'MATERIAL':64,'INGREDIENT':False},'items':{'INGREDIENT:0:example':16,'MATERIAL:1:gudgeon_oil':0}}))
            self.assertEqual(st.config(p),{'default':32,'types':{'MATERIAL':64},'items':{'INGREDIENT:0:example':16}})
    def test_http_routes_and_original_assets(self):
        with tempfile.TemporaryDirectory() as t:
            dash=ph.ProfileDashboard(pathlib.Path(t)/'state.json')
            dash._sync().update(player=P,profile=profile(),selectedCharacter=A,boundCharacter=A,enabled=False)
            server=app.ThreadingHTTPServer(('127.0.0.1',0),st.StackHandler);server.dashboard=dash
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            try:
                base='http://127.0.0.1:'+str(server.server_address[1])
                with urlopen(base+'/') as f:
                    html=f.read()
                    for asset in (b'profile-header.js',b'account-sync.js',b'navigation.js',b'app.js',b'stack-tooltip.js',b'stack-tooltip.css'):self.assertIn(asset,html)
                    self.assertLess(html.index(b'stack-tooltip.js'),html.index(b'account-sync.js'))
                with urlopen(base+'/stack-tooltip.js') as f:self.assertIn(b'window.WynnStackSizes',f.read())
                with urlopen(base+'/stack-tooltip.css') as f:self.assertIn(b'.wst-tooltip',f.read())
                with urlopen(base+'/app.js') as f:self.assertEqual(f.read(),(app.ROOT/'web/app.js').read_bytes())
                with urlopen(base+'/account-sync.js') as f:self.assertIn(st.ACCOUNT_HOOK, f.read())
                with urlopen(base+'/api/state') as f:self.assertIn('backgroundMedia',json.load(f))
                with urlopen(base+'/api/account') as f:self.assertTrue(json.load(f)['ready'])
            finally:server.shutdown();server.server_close();worker.join(2)

if __name__=='__main__':unittest.main()
