import copy
import json
import pathlib
import tempfile
import threading
import time
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import completion_tracker as ct
import dashboard_features as features
import ingredient_substitutions as opt
import server as app
from test_account_sync import profile,A,B,P

D,H=features.extend(ct.CompletionDashboard,ct.CompletionHandler)
SID='scribing-1'
M='MATERIAL:1:oak_paper'
OLD='INGREDIENT:0:coastal_sand'
NEW='INGREDIENT:0:fixture_dust'
CAT='ingredient:fixture'
def catalog_row(key=CAT,name='Fixture Dust',level=1,prof='scribing'):
    return {'key':key,'name':name,'internalName':name,'tier':1,'level':level,
            'professions':[prof],'locations':[],'sourceCount':0}
class SubstitutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
        self.path=self.root/'state.json';self.d=D(self.path)
        self.catalog={CAT:catalog_row(),'ingredient:high':catalog_row('ingredient:high','High',9),
                      'ingredient:wrong':catalog_row('ingredient:wrong','Wrong',1,'cooking')}
        self.d.ingredients.source.replace(self.catalog)
    def tearDown(self):self.tmp.cleanup()
    def row(self,key=NEW,d=None):return next(x for x in (d or self.d).report()['rows'] if x['key']==key)
    def stage(self,d=None):return next(x for x in (d or self.d).report()['stages'] if x['id']==SID)
    def body(self,**overrides):
        return {'stage':SID,'owner':self.d.optimizer_owner(),'ingredient':CAT,'floor':1,
                'slots':6,'estimateMode':'manual','crafts':5,**overrides}
    def preview(self,**kw):return opt.action(self.d,{'action':'preview',**self.body(**kw)})
    def apply(self,**kw):
        p=self.preview(**kw)
        return opt.action(self.d,{'action':'apply',**self.body(**kw),'token':p['token']})
    def action(self,action,**kw):return opt.action(self.d,{'action':action,**self.body(**kw)})

    def test_preview_is_read_only_and_apply_updates_ledger_and_cart(self):
        self.d.action({'action':'log','stage':SID,'ingredient':OLD,'slots':6,'count':1})
        ledger=copy.deepcopy(self.d.data['ledger']);cart=copy.deepcopy(self.d.data['cart'])
        before=self.d.report();p=self.preview()
        self.assertEqual(p['craftsBefore'],3);self.assertEqual(p['craftsAfter'],5)
        self.assertEqual(before,self.d.report())
        x=next(x for x in p['changes'] if x['key']==NEW)
        self.assertEqual(x['after'],30);self.assertIsNone(x['onHand'])
        out=self.apply()
        self.assertEqual(self.stage()['remainingCrafts'],5)
        self.assertEqual(self.row()['remaining'],30)
        self.assertEqual(self.row(M)['remaining'],11) # two professions; one craft already logged
        self.assertEqual(self.d.data['cart'],cart)
        self.assertEqual(self.d.data['ledger'],ledger)
        self.d.action({'action':'count','key':NEW,'value':50})
        self.d.action({'action':'log','stage':SID,'ingredient':NEW,'slots':6,'count':2})
        self.assertEqual(self.stage()['remainingCrafts'],3)
        self.assertEqual(self.row()['remaining'],18);self.assertEqual(self.row()['have'],38)
        self.assertEqual(self.row()['base'],30)
        self.assertEqual(self.d.data['ledger'][0],ledger[0])
        self.assertTrue(self.d.data['ledger'][-1]['optimized'])
        self.d.action({'action':'undo','id':self.d.data['ledger'][-1]['id']})
        self.assertEqual(self.row()['remaining'],30);self.assertEqual(self.row()['have'],50)
        reloaded=D(self.path)
        self.assertEqual(self.row(d=reloaded)['remaining'],30)
        self.assertEqual(reloaded.data['cart'],cart)

    def test_restore_credits_substitution_and_undo_does_not_rewrite_ledger(self):
        self.apply(crafts=6,slots=3)
        self.d.action({'action':'log','stage':SID,'ingredient':NEW,'slots':3,'count':2})
        ledger=copy.deepcopy(self.d.data['ledger'])
        self.action('restore')
        s=self.stage();self.assertNotIn('substitution',s)
        self.assertEqual(sum(s['remaining'][x['key']] for x in s['ingredients']),12)
        self.assertEqual(s['remainingCrafts'],2)
        self.action('undo')
        self.assertEqual(self.stage()['remainingCrafts'],4)
        self.assertEqual(self.row()['remaining'],12)
        self.assertEqual(self.d.data['ledger'],ledger)
        self.d.action({'action':'close_stage','stage':SID,'closed':True})
        self.assertEqual(self.row()['remaining'],0)
        self.d.action({'action':'close_stage','stage':SID,'closed':False})
        self.assertEqual(self.row()['remaining'],12)

    def test_measurement_lock_stale_token_and_validation(self):
        args={'estimateMode':'measured','measurement':{'crafts':10,'xp':2500},'targetXP':1251}
        p=self.preview(**args)
        self.assertEqual(p['craftsAfter'],6)
        with self.assertRaises(ValueError):self.preview(ingredient='ingredient:wrong')
        with self.assertRaises(ValueError):self.preview(ingredient='ingredient:high')
        with self.assertRaises(ValueError):self.preview(**args,slots=3)
        with self.assertRaises(ValueError):self.preview(crafts=0)
        self.d.action({'action':'count','key':M,'value':1})
        with self.assertRaisesRegex(ValueError,'preview changed'):
            opt.action(self.d,{'action':'apply',**self.body(**args),'token':p['token']})
        self.apply(**args)
        with self.assertRaises(ValueError):
            self.d.action({'action':'log','stage':SID,'ingredient':OLD,'slots':6,'count':1})
        self.action('lock',locked=True)
        with self.assertRaises(ValueError):self.preview()
        with self.assertRaises(ValueError):self.action('restore')
        self.action('lock',locked=False);self.action('restore')
        self.assertNotIn('substitution',self.stage())

    def test_independent_registration_and_detector(self):
        bridge=self.root/'config/wynncompanion';bridge.mkdir(parents=True)
        path=bridge/'tracked_items.json'
        app.atomic_json(path,app.FULL);original=path.read_bytes()
        self.d.connect(str(self.root));self.d.data['lastCartPath']=str(path)
        self.apply()
        self.assertEqual((bridge/'tracked_items.before-optimizer.json').read_bytes(),original)
        doc=app.read_json(path)
        self.assertEqual(len(doc['entries']),len(app.FULL['entries'])+1)
        self.assertEqual([e for e in doc['entries'] if app.key(e)==NEW][0]['requiredAmount'],1)
        self.action('track');self.assertEqual(app.read_json(path),doc)
        self.d.action({'action':'detection','mode':'suggest','stage':SID,'ingredient':NEW,'slots':6})
        self.d.data['pending']=[{'id':'old','stage':SID}]
        self.action('restore')
        self.assertEqual(self.d.data['detection']['mode'],'off');self.assertEqual(self.d.data['pending'],[])
        # Non-independent paths must never be overwritten.
        other=bridge/'shopping_list_cart.json';other.write_bytes(original)
        self.d.data['lastCartPath']=str(other);self.apply()
        self.assertEqual(other.read_bytes(),original)
        self.assertIn('requires the standard',self.stage()['substitution']['trackingNote'])

    def test_account_primary_and_api_closed(self):
        self.d._sync().update(player=P,profile=profile(),selectedCharacter=A,boundCharacter=A,lastSuccess=1000)
        self.d._verified_from_selected();self.apply()
        account=self.d.account_report(A)
        row=next(x for x in account['rows'] if x['key']==NEW)
        self.assertEqual(row['required'],30);self.assertEqual(row['breakdown'],[{'character':A,'required':30}])
        self.d._sync()['profile']=profile(10,1);self.d._verified_from_selected()
        self.assertEqual(self.row()['remaining'],0)
        self.assertTrue(self.stage()['apiClosed'])
        self.d.action({'action':'mode','mode':'follow'})
        self.assertFalse(self.d.report()['ingredientPlan']['supported'])
        self.assertNotIn('substitution',self.stage())
        self.d.action({'action':'mode','mode':'import'})
        self.assertIn('substitution',self.stage())
        self.d._sync().update(selectedCharacter=B,boundCharacter=B);self.d._verified_from_selected()
        self.assertNotIn('substitution',self.stage())
        with self.assertRaises(ValueError):opt.action(self.d,{'action':'restore',**self.body(owner=A)})

    def test_http_preview_apply_and_export(self):
        srv=app.ThreadingHTTPServer(('127.0.0.1',0),H);srv.dashboard=self.d
        t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
        url='http://127.0.0.1:'+str(srv.server_address[1])
        def post(p,origin=None):
            h={'Content-Type':'application/json'}
            if origin:h['Origin']=origin
            with urlopen(Request(url+'/api/ingredient-plan',data=json.dumps(p).encode(),headers=h)) as r:return json.load(r)
        try:
            p=post({'action':'preview',**self.body()})
            r=post({'action':'apply',**self.body(),'token':p['token']})
            self.assertEqual(r['ingredientPlan']['active'],1)
            with urlopen(url+'/api/export') as r:doc=json.load(r)
            self.assertEqual(next(e['requiredAmount'] for e in doc['entries'] if app.key(e)==NEW),30)
            with self.assertRaises(HTTPError):post({'action':'preview',**self.body()},'https://example.com')
        finally:srv.shutdown();srv.server_close();t.join(2)
