import tempfile, pathlib, json, time, unittest, threading
from urllib.request import urlopen,Request
import navigation_sync as nav
import profession_sync as ps
import server as app

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
        self.d=ps.SyncedDashboard(self.root/'state.json')
        self.d.data['instance']=str(self.root/'minecraft')
        self.n=nav.Navigation(self.d)
        self.folder=self.n.bridge_dir();self.folder.mkdir(parents=True,exist_ok=True)
        self.status={'schemaVersion':1,'timestamp':int(time.time()*1000),'status':'ready',
            'message':'ready','position':{'x':-700.,'y':35.,'z':-2000.},'requestId':'','result':''}
        app.atomic_json(self.folder/'navigation_status.json',self.status)
    def tearDown(self):self.tmp.cleanup()
    def test_locations(self):
        raw=[{'displayName':'Coastal Sand','internalName':'Coastal Sand','type':'ingredient','droppedBy':[{'name':'Crab','coords':None},{'name':'Crab','coords':[[-737,35,-2015,7],[-704,34,-2035,7],[-737,35,-2015,7]]}]}]
        self.n.lookup.fetch=lambda *_:raw
        r=self.n.locations('INGREDIENT:0:coastal_sand')
        self.assertEqual(len(r['locations']),2)
        self.assertTrue(r['nearestAvailable'])
        self.assertEqual(r['locations'][0]['x'],-704)
    def test_material(self):
        self.n.lookup.fetch=lambda *_:[{'resource':'GUDGEON','level':1,'x':-700,'y':35,'z':-2000},{'resource':'COPPER','level':1,'x':1,'y':4,'z':2}]
        r=self.n.locations('MATERIAL:1:gudgeon_oil')
        self.assertEqual(len(r['locations']),1);self.assertEqual(r['locations'][0]['x'],-700)
        _,warn=nav.gather_locations([], 'Dernic Oil');self.assertTrue(warn)
    def test_best_differs_from_closest(self):
        position={'x':0.,'y':64.,'z':0.}
        def point(x,y,z,name='Node'):
            return {'x':x,'y':y,'z':z,'label':name}
        rows=[point(3,64,0),point(200,64,0),point(205,64,0),
              point(210,64,0),point(210,64,0),point(206,110,0)]
        results,best,near=nav.rank_locations(rows,position,True)
        self.assertEqual(len(results),5)
        self.assertEqual(results[best]['nearbyCount'],3)
        self.assertEqual(results[near]['x'],3)
        self.assertEqual(results[best]['x'],200)
        self.assertEqual(results[best]['isBest'],True)
        self.assertEqual(results[near]['isNearest'],True)
        self.assertNotEqual(best,near)
    def test_exact_coordinates_and_duplicate_mobs(self):
        rows=[{'x':x,'y':64,'z':0,'label':'Crab'} for x in range(150)]
        rows += [{'x':10,'y':64,'z':0,'label':'Crab'},{'x':10,'y':64,'z':0,'label':'Cave Crab'}]
        results,best,nearest=nav.rank_locations(rows,None,False)
        self.assertEqual(len(results),150)
        self.assertIsNotNone(best);self.assertIsNone(nearest)
        self.assertEqual(next(p for p in results if p['x']==10)['label'],'Crab / Cave Crab')
        _,best,nearest=nav.rank_locations(rows,{'x':0,'y':64,'z':0},True,'Ambiguous')
        self.assertIsNone(best);self.assertIsNone(nearest)
    def test_configurable_density_and_boundaries(self):
        from unittest.mock import patch
        rows=[{'x':x,'y':y,'z':z,'label':'Node'} for x,y,z in [(-1,64,-1),(0,64,0),(3,64,4),(0,68,0),(0,69,0),(20,64,0)]]
        with patch.object(nav,'DENSITY_RADIUS',5),patch.object(nav,'VERTICAL_TOLERANCE',4):
            results,_,_=nav.rank_locations(rows,None,True)
        by_coord={(r['x'],r['y'],r['z']):r['nearbyCount'] for r in results}
        self.assertEqual(by_coord[(0,64,0)],4)
        self.assertEqual(by_coord[(20,64,0)],1)
    def test_place_and_offline(self):
        r=self.n.place({'key':'INGREDIENT:0:coastal_sand','x':-737,'y':35,'z':-2015})
        p=json.loads((self.folder/'navigation_request.json').read_text())
        self.assertEqual(r['requestId'],p['id']);self.assertEqual(p['label'],'Coastal Sand')
        with self.assertRaises(ValueError):self.n.place({'key':'unknown','x':0,'y':0,'z':0})
        with self.assertRaises(ValueError):self.n.place({'key':'INGREDIENT:0:coastal_sand','x':'/op','y':35,'z':-2015})
        self.status['timestamp']=0;app.atomic_json(self.folder/'navigation_status.json',self.status)
        with self.assertRaises(ValueError):self.n.place({'key':'INGREDIENT:0:coastal_sand','x':1,'y':2,'z':3})
    def test_http(self):
        server=app.ThreadingHTTPServer(('127.0.0.1',0),nav.Handler);server.dashboard=self.d;server.navigation=self.n
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base='http://127.0.0.1:'+str(server.server_address[1])
        try:
            with urlopen(base+'/') as r:self.assertIn(b'/navigation.js',r.read())
            for p in ('/navigation.js','/navigation.css','/api/navigation/status','/api/professions','/api/state'):
                with urlopen(base+p) as r:self.assertEqual(r.status,200)
            p={'key':'INGREDIENT:0:coastal_sand','x':-737,'y':35,'z':-2015}
            with urlopen(Request(base+'/api/navigation/place',data=json.dumps(p).encode(),headers={'Content-Type':'application/json'})) as r:
                self.assertEqual(json.load(r)['status'],'queued')
        finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
