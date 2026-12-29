#!/usr/bin/env python3
"""Stable, stdlib-only release launcher. Invoked manually; no background updater."""
from __future__ import annotations

import argparse
import contextlib
import datetime
import getpass
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile

try:
    import fcntl
except ImportError:
    fcntl = None

ROOT = Path(__file__).resolve().parent
TAG = re.compile(r'v(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\Z')
REPO = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,99}/[A-Za-z0-9_.-]{1,100}\Z')
ZIP_MAX = 32 * 1024 * 1024
EXTRACT_MAX = 128 * 1024 * 1024
META_MAX = 2 * 1024 * 1024
ENTRY = 'completion_tracker.py'
REQUIRED = {'VERSION', ENTRY, 'server.py', 'profession_sync.py', 'account_sync.py',
            'navigation_sync.py', 'profile_header.py', 'profile_media.py', 'stack_tooltips.py',
            'web/index.html', 'web/app.js', 'web/completion-tracker.js', 'data/plan.json',
            'data/full-cart.json', 'data/cart-1-103.json'}


class UpdateError(Exception):
    pass


def msg(text):
    print(f'[Wynn updater] {text}', flush=True)


def version(tag):
    m = TAG.fullmatch(tag or '') if isinstance(tag, str) else None
    if not m:
        raise UpdateError('Release tags must be stable versions such as v0.3.1.')
    return tuple(map(int, m.groups()))


def repo_name(value):
    value = str(value or '').strip().rstrip('/')
    if value.startswith('https://github.com/'):
        value = value[len('https://github.com/'):]
    if not REPO.fullmatch(value) or any(x in ('.','..') for x in value.split('/')):
        raise UpdateError('Use OWNER/REPOSITORY, for example my-name/wynn-companion.')
    return value.lower()


def read_json(path, default):
    if not path.exists():
        return default
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (OSError, ValueError) as exc:
        raise UpdateError(f'Cannot read updater settings: {path.name}.') from exc


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.write-')
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name)


def write_json(path, data):
    atomic_write(path, (json.dumps(data, indent=2) + '\n').encode())


@contextlib.contextmanager
def install_lock(home):
    if fcntl is None:
        raise UpdateError('This launcher requires Linux or macOS. Use Python directly on Windows.')
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (home/'run.lock').open('a+b') as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise UpdateError('Another updater/dashboard launched by this script is already running.')
        yield lock.fileno()


def approved_url(url):
    u = urlsplit(url)
    return (u.scheme == 'https' and not u.username and not u.password
            and u.port in (None,443) and (u.hostname in ('api.github.com','github.com')
                or (u.hostname or '').endswith('.githubusercontent.com')))


class SafeRedirect(HTTPRedirectHandler):
    """Never forward a private repo credential to a download CDN."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not approved_url(newurl):
            raise UpdateError('Rejected an unexpected release download redirect.')
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected and urlsplit(req.full_url).hostname != urlsplit(newurl).hostname:
            redirected.remove_header('Authorization')
            redirected.unredirected_hdrs.pop('Authorization',None)
        return redirected


class GitHub:
    def __init__(self, repo, token=''):
        self.repo = repo_name(repo)
        self.token = token
        self.opener = build_opener(SafeRedirect())
        self.base = f'https://api.github.com/repos/{self.repo}'

    def read(self, url, limit, accept):
        if not approved_url(url):
            raise UpdateError('Invalid release download URL.')
        headers = {'User-Agent':'Wynn-Companion-Updater/1', 'Accept':accept}
        if urlsplit(url).hostname == 'api.github.com':
            headers['X-GitHub-Api-Version'] = '2022-11-28'
            if self.token:
                headers['Authorization'] = 'Bearer ' + self.token
        try:
            with self.opener.open(Request(url, headers=headers), timeout=12) as response:
                payload = response.read(limit+1)
        except HTTPError as exc:
            if exc.code == 404:
                raise UpdateError('Repository or release is missing, private, or not yet published.') from None
            if exc.code in (401,403,429):
                raise UpdateError(f'GitHub returned HTTP {exc.code}; check read access or rate limits.') from None
            raise UpdateError(f'GitHub returned HTTP {exc.code}.') from None
        except (URLError, TimeoutError, OSError):
            raise UpdateError('Could not reach GitHub.') from None
        if len(payload) > limit:
            raise UpdateError('Release response exceeded the download limit.')
        return payload

    def latest(self):
        raw = self.read(self.base+'/releases/latest', META_MAX, 'application/vnd.github+json')
        try:
            obj = json.loads(raw)
            tag = obj['tag_name']
            version(tag)
            if obj.get('draft') or obj.get('prerelease'):
                raise UpdateError('Latest release is not a stable published release.')
            if not isinstance(obj.get('assets'),list):
                raise ValueError()
            return tag, obj['assets']
        except (KeyError,TypeError,ValueError) as exc:
            raise UpdateError('GitHub returned invalid release metadata.') from exc

    def asset(self, tag, assets, name, limit):
        candidates = [a for a in assets if isinstance(a,dict) and a.get('name')==name]
        if len(candidates)!=1:
            raise UpdateError(f'Release is missing the required asset: {name}')
        asset = candidates[0]
        n = asset.get('size')
        if type(n) is not int or not 0 < n <= limit:
            raise UpdateError(f'Invalid size reported for {name}.')
        if self.token:
            aid = asset.get('id')
            if type(aid) is not int or aid <= 0:
                raise UpdateError('Invalid GitHub asset ID.')
            url = self.base + '/releases/assets/' + str(aid)
        else:
            url = f'https://github.com/{self.repo}/releases/download/{quote(tag,safe="")}/{quote(name,safe="")}'
        data = self.read(url, limit, 'application/octet-stream')
        if len(data)!=n:
            raise UpdateError(f'Incomplete download: {name}')
        digest = asset.get('digest')
        if digest and digest != 'sha256:'+hashlib.sha256(data).hexdigest():
            raise UpdateError(f'GitHub asset digest verification failed: {name}')
        return data

    def download(self, tag, assets):
        name = f'wynn-companion-dashboard-{tag}.zip'
        checksum = self.asset(tag,assets,name+'.sha256',4096)
        try:
            expected, filename = checksum.decode('ascii').strip().split(maxsplit=1)
        except (ValueError,UnicodeError):
            raise UpdateError('Invalid release checksum manifest.') from None
        if not re.fullmatch(r'[0-9a-fA-F]{64}',expected) or filename not in (name,'*'+name):
            raise UpdateError('Release checksum manifest did not identify the correct package.')
        archive = self.asset(tag,assets,name,ZIP_MAX)
        if hashlib.sha256(archive).hexdigest() != expected.lower():
            raise UpdateError('SHA-256 check failed; the update was not installed.')
        return archive


def extract_archive(archive, folder, tag):
    seen = set()
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            entries = z.infolist()
            if not entries or len(entries)>3000:
                raise UpdateError('Invalid release archive size.')
            for info in entries:
                p = PurePosixPath(info.filename)
                mode = stat.S_IFMT(info.external_attr >> 16)
                if (not p.parts or p.is_absolute() or '..' in p.parts
                    or any(':' in x or '\\' in x or x.startswith('.') for x in p.parts)
                    or mode not in (0,stat.S_IFREG,stat.S_IFDIR) or info.flag_bits & 1
                    or p.as_posix() in seen):
                    raise UpdateError('Unsafe path or file in the release archive.')
                # A release may only include shipped code and read-only data.
                if p.parts[0] not in ('web','data','modules') and (len(p.parts)!=1 or not (
                        p.name in REQUIRED or (p.name.endswith('.py') and p.name != 'wynn_update.py') or p.name.endswith('.example.json') or p.name=='README.md')):
                    raise UpdateError('Unexpected file in the release archive.')
                seen.add(p.as_posix())
                total += info.file_size
                if total > EXTRACT_MAX:
                    raise UpdateError('Release archive uncompressed size is too large.')
                dest = folder.joinpath(*p.parts)
                if info.is_dir():
                    dest.mkdir(parents=True,exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(info) as src, dest.open('xb') as out:
                        shutil.copyfileobj(src,out)
        if not REQUIRED.issubset(seen) or any(not (folder/f).is_file() for f in REQUIRED):
            raise UpdateError('Release is missing required dashboard files.')
        if (folder/'VERSION').read_text(encoding='ascii').strip() != tag[1:]:
            raise UpdateError('Version inside release does not match its tag.')
    except (zipfile.BadZipFile, OSError, UnicodeError, RuntimeError) as exc:
        raise UpdateError('Could not extract release archive.') from exc


def launch_env(root):
    env = dict(os.environ)
    env.pop('WYNN_GITHUB_TOKEN',None)
    env['WYNN_COMPANION_CONFIG_DIR'] = str(root)
    return env


def preflight(folder, root):
    try:
        result = subprocess.run([sys.executable,str(folder/ENTRY),'--help'], cwd=root,
              env=launch_env(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
              timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise UpdateError('New dashboard failed its launch preflight.') from None
    if result.returncode:
        raise UpdateError('New dashboard failed its launch preflight (import or data error).')


def backup_state(root, store, args, tag):
    state = Path(args.state).expanduser() if args.state else Path.home()/'.local/share/wynn-companion/state.json'
    if not state.is_absolute():
        state = root/state
    if not state.exists():
        return
    if not state.is_file() or state.stat().st_size > 64*1024*1024:
        raise UpdateError('State file could not be safely backed up; update not activated.')
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    atomic_write(store/'backups'/f'{stamp}-before-{tag}.json',state.read_bytes())


class Installation:
    def __init__(self, root, repo):
        self.root = root
        self.repo = repo_name(repo)
        self.store = root/'.wynn-updater'/self.repo
        self.releases = self.store/'releases'
        self.pointer = self.store/'current.json'
        self.current = read_json(self.pointer, {'active':'legacy','previous':'','held':False})
        for key in ('active','previous'):
            if self.current.get(key) not in ('legacy',''):
                version(self.current.get(key))

    def folder(self, tag):
        if tag == 'legacy':
            return self.root
        version(tag)
        return self.releases/tag

    def valid(self, tag):
        if not tag:
            return False
        folder = self.folder(tag)
        return (folder/ENTRY).is_file() and (tag=='legacy' or
            ((folder/'VERSION').is_file() and (folder/'VERSION').read_text().strip()==tag[1:]
             and all((folder/f).is_file() for f in REQUIRED)))

    def write(self):
        write_json(self.pointer,self.current)

    def install(self, tag, archive, args):
        version(tag)
        self.releases.mkdir(parents=True,exist_ok=True,mode=0o700)
        target = self.folder(tag)
        if target.exists():
            # Never overwrite a previously installed release in place. If a
            # prior attempt left a corrupt directory, stop safely.
            if not self.valid(tag):
                raise UpdateError('Cached release is incomplete; remove that version directory and retry.')
            preflight(target,self.root)
        else:
            staging = Path(tempfile.mkdtemp(prefix='.stage-',dir=self.releases))
            try:
                extract_archive(archive,staging,tag)
                preflight(staging,self.root)
                os.replace(staging,target)
            finally:
                if staging.exists():
                    shutil.rmtree(staging)
        backup_state(self.root,self.store,args,tag)
        previous = self.current.get('active','legacy')
        self.current = {'active':tag,'previous':previous,'held':False}
        self.write()
        msg(f'Activated {tag}. Existing state and local settings were retained.')

    def rollback(self):
        prior = self.current.get('previous')
        if not self.valid(prior):
            raise UpdateError('There is no previous working installation to roll back to.')
        self.current = {'active':prior,'previous':self.current['active'],'held':True}
        self.write()
        msg(f'Rolled back to {prior}; updates held. Use --resume to re-enable updates.')


def read_token(home):
    if token := os.environ.get('WYNN_GITHUB_TOKEN','').strip():
        return token
    file = home/'github-token'
    if file.exists():
        if stat.S_IMODE(file.stat().st_mode)&0o077:
            raise UpdateError('GitHub token file is not private. Run chmod 600 .wynn-updater/github-token.')
        return file.read_text(encoding='utf-8').strip()
    return ''


def dashboard(folder, root, args, lock_fd):
    if not (folder/ENTRY).is_file():
        raise UpdateError('No working dashboard available. Configure the repository and publish a release first.')
    cmd = [sys.executable,str(folder/ENTRY),'--no-browser']
    if args.port is not None:
        cmd += ['--port',str(args.port)]
    if args.instance:
        cmd += ['--instance',args.instance]
    if args.state:
        cmd += ['--state',args.state]
    msg('Starting dashboard. Press Ctrl+C to stop.')
    started = time.monotonic()
    proc = subprocess.Popen(cmd,cwd=root,env=launch_env(root),pass_fds=(lock_fd,))
    try:
        code = proc.wait()
    except KeyboardInterrupt:
        # Ctrl+C reaches both processes in the foreground process group.
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait()
        return 0,False
    return code, bool(code>0 and time.monotonic()-started < 8)


def parser():
    p = argparse.ArgumentParser(description='Check for a published Wynn Companion update, then start it.')
    p.add_argument('--repo', metavar='OWNER/REPO',help='Configure the GitHub release repository.')
    p.add_argument('--offline',action='store_true',help='Start installed version without contacting GitHub.')
    p.add_argument('--check-only',action='store_true',help='Install/check update then exit without starting.')
    switch = p.add_mutually_exclusive_group()
    switch.add_argument('--rollback',action='store_true',help='Select previous version and hold updates.')
    switch.add_argument('--resume',action='store_true',help='Resume updating after rollback.')
    p.add_argument('--set-token',action='store_true',help='Prompt securely for a private GitHub read token.')
    p.add_argument('--clear-token',action='store_true',help='Remove the locally saved GitHub read token.')
    p.add_argument('--port',type=int,help='Dashboard port (default 8765).')
    p.add_argument('--state',help='Existing custom dashboard state path.')
    p.add_argument('--instance',help='Existing Minecraft instance path.')
    p.add_argument('--no-browser',action='store_true',help='Accepted for compatibility; launcher never opens a browser.')
    return p


def main(argv=None, root=ROOT):
    args = parser().parse_args(argv)
    root = Path(root).resolve()
    home = root/'.wynn-updater'
    try:
        with install_lock(home) as lock_fd:
            cfg = read_json(home/'repository.json',{})
            if args.set_token:
                token = getpass.getpass('Read-only GitHub token: ').strip()
                if not token or any(c.isspace() for c in token):
                    raise UpdateError('Token not saved: token was empty or contained whitespace.')
                atomic_write(home/'github-token',token.encode())
                msg('Saved the repository read token locally with private permissions.')
            if args.clear_token:
                (home/'github-token').unlink(missing_ok=True)
            if args.repo:
                cfg = {'repo':repo_name(args.repo)}
                write_json(home/'repository.json',cfg)
            if not cfg.get('repo') and not args.offline:
                if sys.stdin.isatty():
                    entered = input('GitHub repository (OWNER/REPO), or Enter to run local copy: ').strip()
                    if entered:
                        cfg = {'repo':repo_name(entered)}
                        write_json(home/'repository.json',cfg)
            if not cfg.get('repo'):
                if args.check_only:
                    raise UpdateError('No repository configured. Use --repo OWNER/REPO.')
                return dashboard(root,root,args,lock_fd)[0]
            installation = Installation(root,cfg['repo'])
            changed = False
            if args.rollback:
                installation.rollback()
            elif args.resume:
                installation.current['held'] = False
                installation.write()
            if not args.offline and not args.rollback and not installation.current.get('held'):
                try:
                    remote = GitHub(installation.repo,read_token(home))
                    tag,assets = remote.latest()
                    active = installation.current.get('active','legacy')
                    msg(f'Latest published release: {tag}. Installed: {active}.')
                    if not installation.valid(active) or active=='legacy' or version(tag)>version(active):
                        archive = remote.download(tag,assets)
                        installation.install(tag,archive,args)
                        changed = True
                    else:
                        msg('Already up to date; no files downloaded.')
                except (UpdateError, OSError) as exc:
                    if args.check_only or not installation.valid(installation.current.get('active','legacy')):
                        raise
                    msg(f'Update skipped: {exc} Running the installed version instead.')
            elif installation.current.get('held'):
                msg('Updates are held after rollback. Use --resume when ready.')
            if args.check_only:
                return 0
            active=installation.current.get('active','legacy')
            if not installation.valid(active):
                raise UpdateError('Installed version is unavailable. Try again online or restore your backup.')
            code,failed = dashboard(installation.folder(active),root,args,lock_fd)
            if changed and failed and installation.valid(installation.current.get('previous')):
                msg('New version exited during startup. Reverting to previous release.')
                installation.rollback()
                return dashboard(installation.folder(installation.current['active']),root,args,lock_fd)[0]
            return code
    except (UpdateError,OSError,EOFError) as exc:
        msg(str(exc))
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
