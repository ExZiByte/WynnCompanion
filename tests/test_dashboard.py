import json, pathlib, sys, tempfile, time, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name)
        self.d=server.Dashboard(self.root/'state.json')
    def tearDown(self): self.tmp.cleanup()
    def row(self,k):return next(x for x in self.d.report()['rows'] if x['key']==k)
    def test_counts_and_completion(self):
        k='MATERIAL:1:oak_paper';base=self.row(k)['base']
        self.assertFalse(self.row(k)['complete'])
        self.d.action({'action':'count','key':k,'value':base})
        self.assertTrue(self.row(k)['complete'])
        self.d.action({'action':'count','key':k,'value':base-1})
        self.assertFalse(self.row(k)['complete'])
        self.assertEqual(self.row(k)['needed'],1)
        reloaded=server.Dashboard(self.root/'state.json')
        self.assertEqual(reloaded.data['manual'][k],base-1)
    def test_craft_reduces_stock_and_requirement(self):
        s=server.STAGES['scribing-1'];k='MATERIAL:1:oak_paper';base=self.row(k)['base']
        self.d.action({'action':'count','key':k,'value':base})
        self.d.action({'action':'log','stage':s['id'],'count':1,'ingredient':'INGREDIENT:0:coastal_sand','slots':6})
        r=self.row(k)
        self.assertEqual(r['remaining'],base-1);self.assertEqual(r['have'],base-1);self.assertTrue(r['complete'])
        self.assertEqual(self.d.report()['summary']['loggedCrafts'],1)
        lid=self.d.data['ledger'][0]['id'];self.d.action({'action':'undo','id':lid})
        self.assertEqual(self.row(k)['remaining'],base);self.assertEqual(self.row(k)['have'],base)
    def test_stage_retire_and_reopen(self):
        k='MATERIAL:1:oak_paper';base=self.row(k)['base']
        self.d.action({'action':'close_stage','stage':'scribing-1','closed':True})
        self.assertEqual(self.row(k)['remaining'],base-4)
        self.d.action({'action':'close_stage','stage':'scribing-1','closed':False})
        self.assertEqual(self.row(k)['remaining'],base)
    def test_preset_totals(self):
        self.assertEqual(self.d.report()['summary']['base'],535983)
        self.d.action({'action':'preset','preset':'early'})
        self.assertEqual(self.d.report()['summary']['base'],163042)
    def test_bridge_and_detection(self):
        p=self.root/'config/wynncompanion/live.json'; self.d.connect(str(self.root))
        names=['oak_paper','gudgeon_oil','coastal_sand']
        entries=[]
        for i,name in enumerate(names):
            typ='INGREDIENT' if i==2 else 'MATERIAL';tier=0 if i==2 else 1
            n=30
            entries.append({'id':name,'displayName':name,'type':typ,'materialTier':tier,'requiredAmount':100,'inventory':n,'accountBank':0,'characterBank':0,'miscBucket':0,'total':n})
        def write(t):
            server.atomic_json(p,{'schemaVersion':1,'status':'live','timestamp':t,'cartPath':str(self.root/'config/wynnextras/player/shopping_list_cart.json'),'bankCacheAvailable':True,'bankCachePossiblyIncomplete':False,'entries':entries})
            self.d.refresh()
        now=int(time.time()*1000)
        self.d.action({'action':'detection','stage':'scribing-1','mode':'suggest','ingredient':'INGREDIENT:0:coastal_sand','slots':6})
        write(now)
        self.assertEqual(self.row('MATERIAL:1:oak_paper')['have'],30)
        for i,e in enumerate(entries):
            e['inventory']-=6 if i==2 else 1;e['total']=e['inventory']
        write(now+1000)
        self.assertEqual(len(self.d.data['pending']),1)
        self.d.refresh();self.assertEqual(len(self.d.data['pending']),1)
        self.d.action({'action':'confirm','id':self.d.data['pending'][0]['id']})
        self.assertEqual(self.d.report()['summary']['loggedCrafts'],1)
        self.assertEqual(self.row('MATERIAL:1:oak_paper')['removed'],1)
        self.assertEqual(self.row('MATERIAL:1:oak_paper')['have'],29)
    def test_manual_cart_import_and_follow_file(self):
        config=self.root/'config';p=config/'wynnextras/player/shopping_list_cart.json'
        server.atomic_json(p,{'schemaVersion':1,'entries':[{'id':'foo','displayName':'Foo','type':'INGREDIENT','materialTier':0,'requiredAmount':25}]})
        self.d.connect(str(p)); self.d.action({'action':'mode','mode':'follow'});self.d.refresh()
        self.assertEqual(self.d.report()['summary']['base'],25)
        self.assertEqual(server.instance_paths(str(p))[0],config/'wynncompanion/live.json')
    def test_invalid(self):
        with self.assertRaises(ValueError): self.d.action({'action':'count','key':'MATERIAL:1:oak_paper','value':-1})
        with self.assertRaises(ValueError): self.d.action({'action':'log','stage':'scribing-1','count':1,'ingredient':'foo','slots':6})

if __name__=='__main__':unittest.main()
