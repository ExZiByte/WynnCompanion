import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from urllib.request import Request
from unittest.mock import Mock, patch
import zipfile

import wynn_update as u
from scripts.build_release import build

ROOT = Path(__file__).resolve().parents[1]
TAG = 'v'+(ROOT/'VERSION').read_text().strip()


class UpdaterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.archive = build(ROOT,Path(cls.temp.name),TAG).read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root/u.ENTRY).write_text('print("legacy")\n')
        (self.root/'background-media.json').write_text('{"enabled":true}')
        (self.root/'stack-sizes.json').write_text('{"default":64}')
        self.state = self.root/'state.json'
        self.state.write_text('{"crafted":321}')
        self.args = argparse.Namespace(state=str(self.state))
        self.repo='example/wynn-companion'

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_extract_versions_and_preflight(self):
        target = self.root/'unpacked'
        target.mkdir()
        u.extract_archive(self.archive,target,TAG)
        u.preflight(target,self.root)
        self.assertEqual((target/'VERSION').read_text().strip(),TAG[1:])
        self.assertFalse((target/'wynn_update.py').exists())
        self.assertFalse((target/'background-media.json').exists())
        self.assertFalse((target/'state.json').exists())
        self.assertTrue((target/'web/completion-tracker.js').exists())

    def test_install_backup_and_rollback(self):
        i = u.Installation(self.root,self.repo)
        i.install(TAG,self.archive,self.args)
        self.assertTrue(i.valid(TAG))
        self.assertEqual(i.current['active'],TAG)
        self.assertEqual(i.current['previous'],'legacy')
        self.assertEqual(self.state.read_text(),'{"crafted":321}')
        self.assertEqual((self.root/'background-media.json').read_text(),'{"enabled":true}')
        self.assertEqual((self.root/'stack-sizes.json').read_text(),'{"default":64}')
        self.assertEqual(next((i.store/'backups').glob('*.json')).read_text(),self.state.read_text())
        i.rollback()
        self.assertEqual(i.current['active'],'legacy')
        self.assertTrue(i.current['held'])
        self.assertEqual(u.Installation(self.root,self.repo).current,i.current)

    def test_unsafe_archive_and_version_mismatch(self):
        for name in ('../evil.py','/abs','web/../../outside','C:/evil','web\\evil','web/.hidden'):
            with self.subTest(name=name):
                z=io.BytesIO()
                with zipfile.ZipFile(z,'w') as f:f.writestr(name,'evil')
                folder=Path(tempfile.mkdtemp(dir=self.root))
                with self.assertRaises(u.UpdateError):u.extract_archive(z.getvalue(),folder,TAG)
                self.assertFalse((self.root/'evil.py').exists())
        z=io.BytesIO()
        with zipfile.ZipFile(z,'w') as f:
            ent=zipfile.ZipInfo('web/link');ent.external_attr=(stat.S_IFLNK|0o777)<<16
            f.writestr(ent,'../../elsewhere')
        folder=Path(tempfile.mkdtemp(dir=self.root))
        with self.assertRaises(u.UpdateError):u.extract_archive(z.getvalue(),folder,TAG)
        folder=Path(tempfile.mkdtemp(dir=self.root))
        with self.assertRaises(u.UpdateError):u.extract_archive(self.archive,folder,'v999.0.0')

    def test_checksum_and_download(self):
        label=f'wynn-companion-dashboard-{TAG}.zip'
        sha=hashlib.sha256(self.archive).hexdigest()
        g=u.GitHub(self.repo)
        g.asset=Mock(side_effect=[f'{sha}  {label}\n'.encode(),self.archive])
        self.assertEqual(g.download(TAG,[]),self.archive)
        g.asset=Mock(side_effect=[f'{"0"*64}  {label}\n'.encode(),self.archive])
        with self.assertRaisesRegex(u.UpdateError,'SHA-256'):g.download(TAG,[])
        g.asset=Mock(side_effect=[b'invalid'])
        with self.assertRaises(u.UpdateError):g.download(TAG,[])

    def test_github_auth_and_redirect(self):
        g=u.GitHub(self.repo,'secret')
        response=Mock()
        response.__enter__=Mock(return_value=response)
        response.__exit__=Mock(return_value=False)
        response.read.return_value=b'123'
        g.opener=Mock();g.opener.open.return_value=response
        g.read(g.base+'/releases/latest',100,'application/json')
        request=g.opener.open.call_args.args[0]
        self.assertEqual(request.get_header('Authorization'),'Bearer secret')
        new=u.SafeRedirect().redirect_request(request,None,302,'Found',{},'https://release-assets.githubusercontent.com/asset')
        self.assertIsNone(new.get_header('Authorization'))
        with self.assertRaises(u.UpdateError):
            u.SafeRedirect().redirect_request(request,None,302,'Found',{},'https://evil.test/asset')
        with self.assertRaises(u.UpdateError):
            u.SafeRedirect().redirect_request(request,None,302,'Found',{},'http://github.com/asset')
        g.read('https://github.com/example/wynn-companion/releases/download/v0.3.1/file',100,'application/octet-stream')
        self.assertIsNone(g.opener.open.call_args.args[0].get_header('Authorization'))

    def fake_github(self):
        remote=Mock()
        remote.latest.return_value=(TAG,[])
        remote.download.return_value=self.archive
        return remote

    def argv(self,*flags):
        return ['--repo',self.repo,'--state',str(self.state),*flags]

    def test_main_manual_update_no_repeated_download_hold_resume(self):
        remote=self.fake_github()
        with patch.object(u,'GitHub',return_value=remote),patch.object(u,'dashboard',return_value=(0,False)) as dash:
            self.assertEqual(u.main(self.argv(),root=self.root),0)
            self.assertEqual(dash.call_args.args[0].name,TAG)
            self.assertEqual(u.main(self.argv(),root=self.root),0)
            remote.download.assert_called_once()
            self.assertEqual(u.main(self.argv('--rollback'),root=self.root),0)
            self.assertEqual(dash.call_args.args[0],self.root)
            self.assertEqual(u.main(self.argv(),root=self.root),0)
            self.assertEqual(dash.call_args.args[0],self.root)
            remote.download.assert_called_once()
            self.assertEqual(u.main(self.argv('--resume'),root=self.root),0)
            self.assertEqual(dash.call_args.args[0].name,TAG)
            self.assertEqual(remote.download.call_count,2)

    def test_failed_update_and_offline_fallback(self):
        remote=self.fake_github()
        remote.latest.side_effect=u.UpdateError('network unavailable')
        with patch.object(u,'GitHub',return_value=remote) as gh,patch.object(u,'dashboard',return_value=(0,False)) as dash:
            self.assertEqual(u.main(self.argv(),root=self.root),0)
            self.assertEqual(dash.call_args.args[0],self.root)
            before=gh.call_count
            self.assertEqual(u.main(self.argv('--offline'),root=self.root),0)
            self.assertEqual(gh.call_count,before)

    def test_startup_failure_rollback(self):
        remote=self.fake_github()
        with patch.object(u,'GitHub',return_value=remote),patch.object(u,'dashboard',side_effect=[(1,True),(0,False)]) as dash:
            self.assertEqual(u.main(self.argv(),root=self.root),0)
            self.assertEqual(dash.call_count,2)
            self.assertEqual(dash.call_args.args[0],self.root)
        self.assertTrue(u.Installation(self.root,self.repo).current['held'])

    def test_release_cannot_downgrade(self):
        i=u.Installation(self.root,self.repo)
        i.install(TAG,self.archive,self.args)
        remote=self.fake_github()
        remote.latest.return_value=('v0.0.1',[])
        with patch.object(u,'GitHub',return_value=remote),patch.object(u,'dashboard',return_value=(0,False)):
            self.assertEqual(u.main(self.argv(),root=self.root),0)
        remote.download.assert_not_called()
        self.assertEqual(u.Installation(self.root,self.repo).current['active'],TAG)

    def test_lock_and_token_isolation(self):
        home=self.root/'.wynn-updater'
        with u.install_lock(home):
            with self.assertRaises(u.UpdateError):
                with u.install_lock(home):pass
        with patch.dict(os.environ,{'WYNN_GITHUB_TOKEN':'secret'}):
            self.assertEqual(u.read_token(home),'secret')
            env=u.launch_env(self.root)
            self.assertNotIn('WYNN_GITHUB_TOKEN',env)
            self.assertEqual(env['WYNN_COMPANION_CONFIG_DIR'],str(self.root))
        u.atomic_write(home/'github-token',b'fixture')
        self.assertEqual(stat.S_IMODE((home/'github-token').stat().st_mode),0o600)
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(u.read_token(home),'fixture')
            (home/'github-token').chmod(0o644)
            with self.assertRaises(u.UpdateError):u.read_token(home)


if __name__=='__main__':unittest.main()
