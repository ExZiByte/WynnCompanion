#!/usr/bin/env python3
"""Profile header and optional background images; retains the account planner."""
from __future__ import annotations
import base64
import collections
import json
import pathlib
import os
import re
import struct
import threading
import time
from urllib.parse import urlsplit,parse_qs

import profession_sync as ps
import account_sync as ac
import profile_media as media

ROOT=pathlib.Path(__file__).resolve().parent
SKIN_TTL=86400
FAIL_TTL=1800

def skin_url(profile):
    prop=next((p for p in profile.get('properties',[]) if isinstance(p,dict) and p.get('name')=='textures'),None)
    if not prop or not isinstance(prop.get('value'),str) or len(prop['value'])>64000:raise ValueError('No custom skin.')
    textures=json.loads(base64.b64decode(prop['value'],validate=True))
    url=textures['textures']['SKIN']['url']
    u=urlsplit(url)
    if (u.scheme not in ('http','https') or u.netloc!='textures.minecraft.net'
        or u.query or u.fragment or not re.fullmatch(r'/texture/[0-9a-fA-F]{32,128}',u.path)):
        raise ValueError('Unexpected skin texture source.')
    return 'https://textures.minecraft.net'+u.path

def skin_png(data):
    if len(data)<24 or data[:8]!=b'\x89PNG\r\n\x1a\n' or data[12:16]!=b'IHDR':raise ValueError('Not a skin PNG.')
    w,h=struct.unpack('>II',data[16:24])
    if w not in (64,128,256,512) or h not in (w,w//2):raise ValueError('Unexpected Minecraft skin dimensions.')
    return data

class SkinCache:
    def __init__(self):
        self.lock=threading.RLock()
        self.entries=collections.OrderedDict()
        self.fetch=media.read_url
    def get(self,player):
        player=ps.optional_uuid(player)
        if not player:return None
        with self.lock:
            # Serialize cache misses to avoid duplicate calls for base/overlay layers.
            cached=self.entries.get(player)
            if cached and time.monotonic()<cached[0]:
                self.entries.move_to_end(player);return cached[1]
            try:
                raw=self.fetch('https://sessionserver.mojang.com/session/minecraft/profile/'+player.replace('-',''),64000,'application/json')
                profile=json.loads(raw)
                if ps.optional_uuid(profile.get('id'))!=player:raise ValueError('Mojang returned another player.')
                png=skin_png(self.fetch(skin_url(profile),1_000_000,'image/png'))
            except Exception:png=None
            self.entries[player]=(time.monotonic()+(SKIN_TTL if png else FAIL_TTL),png)
            self.entries.move_to_end(player)
            while len(self.entries)>8:self.entries.popitem(last=False)
            return png

class ProfileDashboard(ac.AccountDashboard):
    def __init__(self,path):
        super().__init__(path)
        self.background_media=media.BackgroundMedia(pathlib.Path(os.environ.get('WYNN_COMPANION_CONFIG_DIR',str(ROOT)))/'background-media.json')
        self.skins=SkinCache()
    def _query(self,generation,player):
        with self.lock:before=self._sync().get('lastSuccess',0)
        super()._query(generation,player)
        with self.lock:
            s=self._sync()
            success=(generation==self._sync_generation and s.get('player')==player and s.get('enabled') and not s.get('error')
                     and s.get('lastSuccess',0)!=before and s.get('lastSuccess')==s.get('lastChecked'))
            interval=s.get('intervalSeconds',ps.DEFAULT_INTERVAL)
        if success:self.background_media.success(interval)
    def report(self):
        r=super().report()
        r['backgroundMedia']=self.background_media.status()
        return r
    def skin_for(self,player):
        with self.lock:
            allowed=ps.optional_uuid(self._sync().get('profile',{}).get('playerUuid'))
        if not allowed or player!=allowed:return None
        return self.skins.get(player)

class ProfileHandler(ac.AccountHandler):
    def send_bytes(self,body,content_type,code=200):
        if code==200 and content_type.startswith('text/html') and urlsplit(self.path).path in ('/','/index.html'):
            injection=b'<link rel="stylesheet" href="/profile-header.css"><script src="/profile-header.js" defer></script>'
            body=body.replace(b'</head>',injection+b'</head>',1) if b'</head>' in body else injection+body
        return super().send_bytes(body,content_type,code)
    def do_GET(self):
        u=urlsplit(self.path)
        if u.path not in ('/profile-header.js','/profile-header.css','/api/profile-skin','/api/profile-background'):
            return super().do_GET()
        if not self.allowed():return self.send_json({'error':'Local access only'},403)
        try:
            if u.path=='/api/profile-skin':
                player=ps.optional_uuid(parse_qs(u.query).get('uuid',[''])[0])
                png=self.server.dashboard.skin_for(player)
                if png is None:return self.send_json({'error':'Skin unavailable'},404)
                return self.send_bytes(png,'image/png')
            if u.path=='/api/profile-background':
                image=self.server.dashboard.background_media.image(parse_qs(u.query).get('id',[''])[0])
                if not image:return self.send_json({'error':'Background unavailable'},404)
                return self.send_bytes(*image)
            kind='text/javascript; charset=utf-8' if u.path.endswith('.js') else 'text/css; charset=utf-8'
            return self.send_bytes((ROOT/'web'/u.path.lstrip('/')).read_bytes(),kind)
        except (ValueError,TypeError,OSError,KeyError) as e:return self.send_json({'error':'Profile asset unavailable'},404)

if __name__=='__main__':
    ps.SyncedDashboard=ProfileDashboard
    ps.SyncedHandler=ProfileHandler
    ps.main()
