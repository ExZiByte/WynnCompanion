import pathlib
import tempfile
import threading
import unittest
from urllib.request import urlopen
import completion_tracker as ct
import dashboard_features as features
import server as app

class TestOptimizerAssets(unittest.TestCase):
    def test_assets(self):
        Dashboard,Handler=features.extend(ct.CompletionDashboard,ct.CompletionHandler)
        with tempfile.TemporaryDirectory() as td:
            d=Dashboard(pathlib.Path(td)/'state.json')
            srv=app.ThreadingHTTPServer(('127.0.0.1',0),Handler);srv.dashboard=d
            thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
            base='http://127.0.0.1:'+str(srv.server_address[1])
            try:
                with urlopen(base+'/') as r:
                    body=r.read()
                    self.assertIn(b'ingredient-optimizer.js',body);self.assertIn(b'ingredient-optimizer.css',body)
                    self.assertIn(b'material-finder.js',body)
                with urlopen(base+'/ingredient-optimizer.js') as r:self.assertIn(b'Ingredient optimizer',r.read())
                with urlopen(base+'/ingredient-optimizer.css') as r:self.assertIn(b'.wio-row',r.read())
            finally:srv.shutdown();srv.server_close();thread.join(2)
