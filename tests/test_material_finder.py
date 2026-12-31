import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock
from urllib.request import urlopen
from urllib.error import HTTPError

import completion_tracker as ct
import dashboard_features as features
import ingredient_catalog as ic
import material_catalog as mc
import navigation_sync as nav
import server as app

Dashboard,Handler=features.extend(ct.CompletionDashboard,ct.CompletionHandler)

def items():
    return {'results':[
        {'type':'ingredient','displayName':'Dust','internalName':'dust','tier':'TIER_1'},
        {'type':'material','displayName':'Oak Wood','internalName':'oak_wood','tier':'TIER_1','chances':{'TIER_1':89,'TIER_2':10,'TIER_3':1}},
        {'type':'material','displayName':'Oak Plank','internalName':'oak_plank','tier':'TIER_3'},
        {'type':'material','displayName':'Teststone Ingot','internalName':'teststone_ingot','chances':{'TIER_2':100},'requirements':{'level':125}},
        {'type':'weapon','displayName':'Fixture weapon'}]}

def nodes():
    return [
        {'resource':'OAK','type':'NODE','x':4,'y':64,'z':4,'level':1},
        {'resource':'OAK','type':'WALL','x':6,'y':64,'z':6,'level':1},
        {'resource':'OAK','type':'NODE','x':4,'y':64,'z':4,'level':1},
        {'resource':'OAK','x':300,'y':64,'z':300,'level':1},
        {'resource':'DERNIC','x':4,'y':64,'z':4,'level':105},
        {'resource':'DERNIC_FISH','x':7,'y':64,'z':7,'level':105},
        {'resource':'TESTSTONE','x':100,'y':64,'z':100,'level':125},
        {'resource':'TESTSTONE','x':9,'y':9999,'z':8,'level':125}]
class MaterialTests(unittest.TestCase):
    def test_reference_and_normalization(self):
        self.assertEqual(len(mc.REFERENCE),112)
        self.assertTrue(all(mc.identity(i['name']) in mc.REFERENCE for s in app.PLAN for i in s['materials']))
        self.assertEqual(mc.REFERENCE[mc.identity('Oak Wood')]['level'],1)
        self.assertEqual(mc.REFERENCE[mc.identity('Cinnabar Gem')]['level'],115)
        self.assertEqual(mc.REFERENCE[mc.identity('Dernic Oil')]['profession'],'fishing')
        self.assertEqual(mc.REFERENCE[mc.identity('Wheat Grains')]['usedBy'],['cooking','alchemism'])
        result=mc.normalize_materials(items())
        self.assertEqual(len(result),2)
        self.assertEqual(result[mc.identity('Oak Plank')]['tiers'],[1,2,3])
        self.assertEqual(result[mc.identity('Teststone Ingot')]['tiers'],[2])
        self.assertEqual(ic.ingredient_tier('TIER_1'),1)
        with self.assertRaises(ValueError):mc.normalize_nodes([])
    def test_combined_catalog_and_navigation(self):
        with tempfile.TemporaryDirectory() as td:
            d=Dashboard(Path(td)/'state.json')
            d.api.get=Mock(side_effect=lambda path,*args,**kwargs: items() if path.startswith('item/') else nodes())
            d.ingredients.source.replace(d.ingredients.fetch())
            d.materials.nodes.replace(d.materials.nodes.fetch())
            self.assertEqual(d.ingredients.report()['total'],1)
            r=d.materials.report()
            self.assertEqual(r['total'],113)
            self.assertEqual(d.api.get.call_count,2)
            oak=next(x for x in r['data'] if x['key']==mc.identity('Oak Plank'))
            self.assertEqual(oak['sourceCount'],3);self.assertEqual(oak['tiers'],[1,2,3])
            self.assertIn('Oak Plank',oak['aliases'])
            extra=next(x for x in r['data'] if x['name']=='Teststone Ingot')
            self.assertEqual(extra['sourceCount'],1)
            self.assertNotIn('locations',extra)
            n=nav.Navigation(d);n.lookup.fetch=Mock(side_effect=AssertionError('No repeated network request'))
            n.status=Mock(return_value={'status':'ready','position':{'x':300,'y':64,'z':300}})
            result=n.locations(oak['key'])
            self.assertEqual(result['densityMetric'],'gathering nodes')
            self.assertEqual(result['locations'][result['bestIndex']]['nearbyCount'],2)
            self.assertEqual(result['locations'][result['nearestIndex']]['x'],300)
            self.assertEqual(n.locations('MATERIAL:1:oak_wood')['total'],3)
            generic=n.locations(mc.identity('Dernic Paper'))
            self.assertTrue(generic['warning']);self.assertIsNone(generic['bestIndex']);self.assertIsNone(generic['nearestIndex'])
            specific=n.locations(mc.identity('Dernic Oil'))
            self.assertFalse(specific['warning']);self.assertEqual(specific['locations'][0]['x'],7)
            n.bridge_dir=Mock(return_value=Path(td))
            self.assertEqual(n.place({'key':extra['key'],'x':100,'y':64,'z':100})['status'],'queued')
            self.assertEqual(json.loads((Path(td)/'navigation_request.json').read_text())['label'],'Teststone Ingot')
            with self.assertRaises(ValueError):n.locations('material:forged')
            n.lookup.fetch.assert_not_called()
    def test_reference_offline_and_http(self):
        with tempfile.TemporaryDirectory() as td:
            d=Dashboard(Path(td)/'state.json')
            # Avoid background network; fallback remains searchable with unknown counts.
            d.ingredients.source.ensure=Mock()
            d.materials.nodes.ensure=Mock()
            r=d.materials.report()
            self.assertTrue(r['loaded']);self.assertEqual(r['total'],112)
            self.assertFalse(r['nodesLoaded']);self.assertTrue(all(x['sourceCount'] is None for x in r['data']))
            with self.assertRaises(ValueError):nav.Navigation(d).locations(mc.identity('Oak Wood'))
            srv=app.ThreadingHTTPServer(('127.0.0.1',0),Handler);srv.dashboard=d
            t=threading.Thread(target=srv.serve_forever,daemon=True);t.start();base='http://127.0.0.1:'+str(srv.server_address[1])
            try:
                with urlopen(base+'/') as f:self.assertIn(b'material-finder.js',f.read())
                with urlopen(base+'/material-finder.js') as f:self.assertIn(b'Material finder',f.read())
                with urlopen(base+'/api/materials') as f:self.assertEqual(json.load(f)['total'],112)
                with self.assertRaises(HTTPError):urlopen(base+'/api/navigation/locations?key=material%3Aforged')
            finally:srv.shutdown();srv.server_close();t.join(2)
if __name__=='__main__':unittest.main()
