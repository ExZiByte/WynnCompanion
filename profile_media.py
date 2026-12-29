"""Bounded read-only image feeds for the optional D100 background."""
from __future__ import annotations
import base64
import json
import pathlib
import random
import re
import threading
import time
import uuid
from urllib.parse import urlsplit, urlunsplit, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler

MAX_LIST=256_000
MAX_IMAGE=6_000_000
MAX_IMAGES=500
MAX_FEEDS=4
ZIPLINE_PAGE_SIZE=50
EXTENSIONS={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.gif':'image/gif'}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def read_url(url,limit,accept,auth=''):
    headers={'Accept':accept,'User-Agent':'WynnCompanion-Media/0.2.7'}
    if auth:headers['Authorization']=auth
    with build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=7) as r:
        data=r.read(limit+1)
        if len(data)>limit:raise ValueError('Remote media exceeds the size limit.')
        return data

def image_type(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):return 'image/png'
    if data.startswith(b'\xff\xd8\xff'):return 'image/jpeg'
    if data[:4]==b'RIFF' and data[8:12]==b'WEBP':return 'image/webp'
    if data.startswith((b'GIF87a',b'GIF89a')):return 'image/gif'
    raise ValueError('Unsupported or invalid image.')

def config_feeds(path):
    """Only explicit enabled local configuration can authorize network access."""
    try:
        if not path.is_file() or path.stat().st_size>64_000:return []
        config=json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(config,dict) or config.get('enabled') is not True:return []
        feeds=[]
        for f in config.get('feeds',[])[:MAX_FEEDS]:
            if isinstance(f,str):f={'url':f}
            if not isinstance(f,dict):continue
            u=urlsplit(f.get('url',''))
            if (u.scheme!='https' or not u.hostname or u.username is not None or u.password is not None
                or u.query or u.fragment or not u.path.startswith('/') or u.path=='/'):
                continue
            # A public Zipline folder uses its read-only JSON API, not its HTML.
            folder=re.fullmatch(r'/(?:api/server/)?folder/([A-Za-z0-9_-]{1,128})/?',u.path)
            if folder:
                kind='zipline'
                listing=urlunsplit((u.scheme,u.netloc,'/api/server/folder/'+folder[1],'',''))
                directory='/raw/'
            else:
                kind='static'
                if not (u.path.endswith('/') or u.path.lower().endswith('.json')):continue
                directory=u.path if u.path.endswith('/') else u.path.rsplit('/',1)[0]+'/'
                listing=urlunsplit(u)
            auth=''
            user=f.get('username','');password=f.get('password','')
            if user or password:
                if not isinstance(user,str) or not isinstance(password,str) or not user or ':' in user:continue
                auth='Basic '+base64.b64encode((user+':'+password).encode('utf-8')).decode('ascii')
            feeds.append({'url':listing,'directory':urlunsplit((u.scheme,u.netloc,directory,'','')),'auth':auth,'kind':kind})
        return feeds
    except (OSError,ValueError,TypeError,AttributeError):return []

def list_names(raw,kind='static'):
    """Support Zipline's public page, Caddy JSON, and image-name manifests."""
    data=json.loads(raw) if isinstance(raw,(bytes,str)) else raw
    if kind=='zipline':
        if not isinstance(data,dict) or not isinstance(data.get('folder'),dict) or data['folder'].get('public') is not True:
            raise ValueError('Expected a public Zipline folder.')
        data=data.get('page')
    elif isinstance(data,dict):data=data.get('images')
    if not isinstance(data,list):raise ValueError('Expected a list of image filenames.')
    names=[]
    seen=set()
    for entry in data[:MAX_IMAGES]:
        if isinstance(entry,dict):
            if entry.get('is_dir') or entry.get('isDir') or entry.get('is_symlink') or entry.get('isSymlink'):continue
            if entry.get('password'):continue
            if kind=='zipline' and entry.get('type') not in EXTENSIONS.values():continue
            size=entry.get('size')
            if isinstance(size,(int,float)) and (size<0 or size>MAX_IMAGE):continue
            entry=entry.get('name')
        elif kind=='zipline':continue
        # Do not trust any remote URL, path, metadata or executable content.
        if (not isinstance(entry,str) or not 0<len(entry)<=180 or entry.startswith('.')
            or '/' in entry or '\\' in entry or any(ord(c)<32 or ord(c)==127 for c in entry)
            or pathlib.PurePosixPath(entry).suffix.lower() not in EXTENSIONS):continue
        if entry not in seen:names.append(entry);seen.add(entry)
    return names

def fetch_names(feed,fetch,deadline):
    if feed['kind']!='zipline':
        return list_names(fetch(feed['url'],MAX_LIST,'application/json',feed['auth']))
    # The public API returns {folder, page, total, pages}. Limit work and bytes
    # even if a folder has many files, and do not follow any URLs from the JSON.
    names=[]
    for page in range(1,MAX_IMAGES//ZIPLINE_PAGE_SIZE+1):
        if time.monotonic()>=deadline:break
        url=feed['url']+f'?page={page}&perpage={ZIPLINE_PAGE_SIZE}'
        data=json.loads(fetch(url,MAX_LIST,'application/json',feed['auth']))
        names.extend(list_names(data,'zipline'))
        pages=data.get('pages',1)
        if not isinstance(pages,int) or page>=pages or len(names)>=MAX_IMAGES:break
    return list(dict.fromkeys(names))[:MAX_IMAGES]

class BackgroundMedia:
    def __init__(self,config):
        self.config=pathlib.Path(config)
        self.lock=threading.RLock()
        self.rng=random.SystemRandom()
        self.fetch=read_url
        self.busy=False
        self.event=None
        self.deadline=0.
        self.bytes=None
        self.mime=None

    def success(self,interval):
        # One roll per successful server-side sync, not per client or browser refresh.
        feeds=config_feeds(self.config)
        if not feeds or self.rng.randint(1,100)!=100:return False
        with self.lock:
            if self.busy:return False
            self.busy=True
            deadline=time.monotonic()+max(1,int(interval))
        threading.Thread(target=self._choose,args=(feeds,deadline),name='Wynn Companion background media',daemon=True).start()
        return True

    def _choose(self,feeds,deadline):
        try:
            choices=[];seen=set()
            for feed in feeds:
                if time.monotonic()>=deadline:break
                try:
                    # HTTPS read-only directory listing. No Wynncraft identifiers,
                    # game state, cookies, browser data or commands are sent.
                    names=fetch_names(feed,self.fetch,deadline)
                except Exception:continue
                for name in names:
                    url=feed['directory']+quote(name,safe='')
                    if url not in seen:
                        seen.add(url);choices.append((url,feed['auth']))
            if not choices or time.monotonic()>=deadline:return
            # D100 success -> a uniform second roll across all unique image URLs.
            url,auth=self.rng.choice(choices)
            data=self.fetch(url,MAX_IMAGE,'image/png,image/jpeg,image/webp,image/gif',auth)
            mime=image_type(data)
            with self.lock:
                if time.monotonic()>=deadline:return
                self.event=uuid.uuid4().hex
                self.deadline=deadline
                self.bytes=data
                self.mime=mime
        except Exception:
            # Optional image service failure never prevents profession sync or gameplay.
            return
        finally:
            with self.lock:self.busy=False

    def _expire(self):
        if self.event and time.monotonic()>=self.deadline:
            self.event=None;self.bytes=None;self.mime=None;self.deadline=0.

    def status(self):
        with self.lock:
            self._expire()
            if not self.event:return {'active':False}
            return {'active':True,'id':self.event,
                    'remainingMs':max(0,int((self.deadline-time.monotonic())*1000))}

    def image(self,event):
        with self.lock:
            self._expire()
            if not self.event or event!=self.event:return None
            return self.bytes,self.mime
