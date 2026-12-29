"""Server-only Wynncraft authentication and shared rate-limit telemetry."""
import contextlib
import json
import os
import pathlib
import re
import stat
import tempfile
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

BASE='https://api.wynncraft.com/v3/'
BUCKETS=('PLAYER','MAP','ITEMS','GUILD','LEADERBOARDS','SHARED')
ROOT=pathlib.Path(__file__).resolve().parent

class ApiCooldown(ValueError):
    def __init__(self, delay):
        self.delay=max(1,int(delay)+1)
        super().__init__('Wynncraft API bucket is in cooldown. Retrying later.')

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):return None

def config_dir():
    return pathlib.Path(os.environ.get('WYNN_COMPANION_CONFIG_DIR',str(ROOT)))

def safe_write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.wynn-')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as fp:
            json.dump(obj,fp);fp.flush();os.fsync(fp.fileno())
        os.replace(name,path)
    finally:
        with contextlib.suppress(FileNotFoundError):os.unlink(name)

def token_value(value):
    if not isinstance(value,str):raise ValueError('Enter a Wynncraft API token.')
    s=value.strip()
    if not 8<=len(s)<=4096 or any(ord(c)<33 or ord(c)>126 for c in s):
        raise ValueError('Invalid token format. Enter the token only, not Bearer or quotes.')
    return s

def integer(h,key):
    try:
        n=int(h.get(key,''))
        return n if n>=0 else None
    except (ValueError,TypeError):return None

def rate_info(headers,bucket,now,status):
    b=headers.get('RateLimit-Bucket',bucket)
    if b not in BUCKETS:b=bucket
    remaining=integer(headers,'RateLimit-Remaining')
    limit=integer(headers,'RateLimit-Limit')
    reset=integer(headers,'RateLimit-Reset')
    if reset is not None and reset>1_000_000_000:reset=max(0,reset-int(now))
    retry=integer(headers,'Retry-After')
    reset_at=now+reset if reset is not None else None
    if status==429:
        reset_at=max(reset_at or now,now+max(1,retry or 0,60 if reset is None else 0))
        remaining=0
    return b,{'remaining':remaining,'limit':limit,'resetAt':int(reset_at*1000) if reset_at is not None else None,
              'observedAt':int(now*1000),'status':status}

class WynnApi:
    def __init__(self, path=None):
        self.path=pathlib.Path(path) if path else config_dir()/'api-token.json'
        self.lock=threading.RLock()
        self._token='';self._verified=False;self._warning='';self._revision=0
        self._rates={};self._blocked={}
        try:
            if self.path.exists():
                if self.path.is_symlink() or not self.path.is_file() or stat.S_IMODE(self.path.stat().st_mode)&0o077:
                    raise ValueError('Token file must be a private regular file (mode 600).')
                if self.path.stat().st_size>8192:raise ValueError('Token file too large.')
                self._token=token_value(json.loads(self.path.read_text()).get('token'))
        except (ValueError,TypeError,AttributeError,OSError):
            self._warning='Local Wynncraft token file could not be read securely. Save a token again in Settings.'
    def report(self):
        with self.lock:
            now=int(time.time()*1000)
            buckets={}
            for b in BUCKETS:
                r=self._rates.get(b)
                if not r:buckets[b]=None
                else:
                    r=dict(r)
                    if r['resetAt'] is not None and r['resetAt']<=now:r['remaining']=None
                    buckets[b]=r
            return {'configured':bool(self._token),'authenticated':bool(self._token and self._verified),
                    'mode':'authenticated' if self._token and self._verified else 'configured' if self._token else 'guest',
                    'warning':self._warning,'buckets':buckets}
    def _observe(self,headers,bucket,status,revision):
        with self.lock:
            if revision!=self._revision:return
            b,info=rate_info(headers,bucket,time.time(),status)
            if any(info[k] is not None for k in ('remaining','limit','resetAt')):self._rates[b]=info
            if status==429 or (info['remaining']==0 and info['resetAt'] is not None):
                self._blocked[b]=max(self._blocked.get(b,0),(info['resetAt'] or int((time.time()+60)*1000))/1000)
            usertype=headers.get('UserType','').upper()
            if self._token and status<400 and (usertype in ('TOKEN','OAUTH') or info['limit']==120):
                self._verified=True;self._warning=''
            elif self._token and status==401:
                self._verified=False;self._warning='Wynncraft rejected the saved token. Replace it or return to guest mode.'
    def open(self,url,bucket,timeout=9):
        p=urlsplit(url)
        if p.scheme!='https' or p.netloc!='api.wynncraft.com' or not p.path.startswith('/v3/') or bucket not in BUCKETS:
            raise ValueError('Invalid Wynncraft API destination.')
        with self.lock:
            delay=self._blocked.get(bucket,0)-time.time()
            if delay>0:raise ApiCooldown(delay)
            token=self._token;revision=self._revision
        headers={'Accept':'application/json','User-Agent':'WynnCompanion/0.3.2'}
        if token:headers['Authorization']='Bearer '+token
        try:
            response=build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=timeout)
        except HTTPError as exc:
            self._observe(exc.headers,bucket,exc.code,revision)
            raise
        self._observe(response.headers,bucket,getattr(response,'status',200) if isinstance(getattr(response,'status',200),int) else 200,revision)
        return response
    def get(self,path,bucket='MAP',limit=8_000_000):
        with self.open(BASE+path,bucket) as response:
            data=response.read(limit+1)
            if len(data)>limit:raise ValueError('API response too large.')
            return json.loads(data)
    def test(self,candidate=None):
        with self.lock:current=self._token
        token=token_value(candidate) if candidate else current
        if not token:raise ValueError('Enter a Wynncraft token first.')
        # A small public endpoint works for both personal and Public Mode tokens.
        req=Request(BASE+'map/quests',headers={'Accept':'application/json','User-Agent':'WynnCompanion/0.3.2','Authorization':'Bearer '+token})
        try:
            with build_opener(NoRedirect()).open(req,timeout=9) as r:
                h=r.headers
                if h.get('UserType','').upper() not in ('TOKEN','OAUTH') and integer(h,'RateLimit-Limit')!=120:
                    raise ValueError('API did not confirm authenticated access. Verify the token.')
                r.read(16000)
                b,info=rate_info(h,'MAP',time.time(),200)
        except HTTPError as exc:
            raise ValueError(f'Authentication test failed (HTTP {exc.code}).') from None
        except (OSError,TimeoutError):
            raise ValueError('Could not reach Wynncraft for authentication test.') from None
        return b,info
    def save(self, candidate):
        token=token_value(candidate)
        b,info=self.test(token)
        safe_write(self.path,{'token':token})
        with self.lock:
            self._token=token;self._revision+=1;self._verified=True;self._warning=''
            self._rates={b:info};self._blocked={}
            if info.get('remaining')==0 and info.get('resetAt'):
                self._blocked[b]=info['resetAt']/1000
    def remove(self):
        self.path.unlink(missing_ok=True)
        with self.lock:
            self._token='';self._revision+=1;self._verified=False;self._warning='';self._rates={};self._blocked={}
