"""Run from the installed dashboard folder: python3 -m unittest discover -s tests -p test_sync_countdown.py."""
import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import profession_sync as ps

HERE=pathlib.Path(__file__).resolve().parent
INSTALLER=HERE.parent/'install-sync-countdown.py'
spec=importlib.util.spec_from_file_location('countdown_installer',INSTALLER)
installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)

class CountdownTests(unittest.TestCase):
    def test_schedule_gates(self):
        with tempfile.TemporaryDirectory() as td:
            path=pathlib.Path(td)/'state.json'
            d=ps.SyncedDashboard(path)
            s=d._sync()
            with patch.object(ps.time,'monotonic',return_value=100.0), patch.object(ps.time,'time',return_value=1000.0):
                self.assertIsNone(d.profession_report()['nextSyncInMs'])
                s['player']='TestPlayer'
                d._last_attempt=100.0
                d._next_attempt=120.0
                self.assertEqual(d.profession_report()['nextSyncInMs'],20000)
                # A cooldown persisted through server restart has priority.
                d._next_attempt=0
                d._last_attempt=0
                s['errorUntil']=1060000
                self.assertEqual(d.report()['professionSync']['nextSyncInMs'],60000)
                s['errorUntil']=0
                d._last_attempt=99.0
                self.assertEqual(d.profession_report()['nextSyncInMs'],9000)
                d._last_attempt=0
                self.assertEqual(d.profession_report()['nextSyncInMs'],0)
                # A report is read-only. No API calls or state writes.
                self.assertFalse(path.exists())
                d._sync_busy=True
                report=d.profession_report()
                self.assertEqual(report['status'],'working')
                self.assertIsNone(report['nextSyncInMs'])
                d._sync_busy=False
                s['enabled']=False
                self.assertIsNone(d.profession_report()['nextSyncInMs'])
    def test_interval_and_failure(self):
        with tempfile.TemporaryDirectory() as td:
            d=ps.SyncedDashboard(pathlib.Path(td)/'state.json')
            s=d._sync();s['player']='TestPlayer';s['intervalSeconds']=45
            with patch.object(ps.time,'monotonic',return_value=100.0), patch.object(ps.time,'time',return_value=1000.0),patch.object(ps.threading,'Thread') as thread:
                self.assertTrue(d._schedule())
                self.assertEqual(d._next_attempt,145.0)
                self.assertEqual(thread.call_count,1)
                def fail(_):raise ps.ApiProblem('Cooldown',120)
                d._sync_fetch=fail
                d._query(0,'TestPlayer')
                self.assertEqual(d.profession_report()['nextSyncInMs'],120000)
                self.assertFalse(d._schedule(force=True))
                self.assertEqual(thread.call_count,1)
    def test_installer_idempotent_and_preserves_edits(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);(root/'web').mkdir()
            (root/'server.py').write_text('# base')
            original=("class Mock:\n"+installer.METHOD_ANCHOR+"\n"
                "        with self.lock:\n            s={}\n"+installer.REPORT_ANCHOR+"}\n"
                "# user customization\n").encode()
            (root/'profession_sync.py').write_bytes(original)
            js=b'// custom JS\n// BEGIN WYNN_CRAFT_EXPAND_V2\nconsole.log("craft")\n// END WYNN_CRAFT_EXPAND_V2\n'
            css=b'/* custom CSS */\n/* BEGIN WYNN_CRAFT_EXPAND_V2 */\n.test{}\n/* END WYNN_CRAFT_EXPAND_V2 */\n'
            (root/'web/profession-sync.js').write_bytes(js)
            (root/'web/profession-sync.css').write_bytes(css)
            state=root/'state.json';state.write_bytes(b'{"custom":true}')
            installer.install(root)
            files=[root/'profession_sync.py',root/'web/profession-sync.js',root/'web/profession-sync.css']
            result=[p.read_bytes() for p in files]
            self.assertIn(b'# user customization',result[0])
            self.assertTrue(result[1].startswith(js))
            self.assertTrue(result[2].startswith(css))
            self.assertEqual(state.read_bytes(),b'{"custom":true}')
            backup=list(root.glob('.sync-countdown-backup-*'))
            self.assertEqual(len(backup),1)
            self.assertEqual((backup[0]/'profession_sync.py').read_bytes(),original)
            self.assertEqual((backup[0]/'web/profession-sync.js').read_bytes(),js)
            installer.install(root)
            self.assertEqual([p.read_bytes() for p in files],result)
            self.assertEqual(list(root.glob('.sync-countdown-backup-*')),backup)
            # An unrecognized modified source is not overwritten.
            files[0].write_bytes(b'# custom incompatible Python')
            with self.assertRaises(ValueError):installer.install(root)
            self.assertEqual(files[0].read_bytes(),b'# custom incompatible Python')
            self.assertEqual([p.read_bytes() for p in files[1:]],result[1:])

if __name__=='__main__':unittest.main()
