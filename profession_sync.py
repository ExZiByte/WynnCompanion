#!/usr/bin/env python3
"""Additive Wynn Companion profession sync, using the existing app and state."""
from __future__ import annotations
import copy
import json
import pathlib
import re
import threading
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

import server as app
from wynn_api import ApiCooldown

ROOT=pathlib.Path(__file__).resolve().parent
PROFESSIONS=('alchemism','armouring','cooking','jeweling','scribing','tailoring','weaponsmithing','woodworking')
GATHERING=('farming','fishing','mining','woodcutting')
API='https://api.wynncraft.com/v3/player/'
DEFAULT_INTERVAL=20
MIN_INTERVAL=10
MAX_RESPONSE=8_000_000
BASE_DASHBOARD=app.Dashboard
BASE_HANDLER=app.Handler

class ApiProblem(ValueError):
    def __init__(self,message,delay=60):
        super().__init__(message)
        self.delay=delay

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

def player_identifier(value):
    value=str(value or '').strip()
    try:
        return str(uuid.UUID(value))
    except (ValueError,AttributeError):
        if re.fullmatch(r'[A-Za-z0-9_]{1,16}',value): return value
        raise ValueError('Enter a valid Minecraft username or player UUID.')

def optional_uuid(value):
    try:return str(uuid.UUID(str(value)))
    except (ValueError,AttributeError,TypeError):return ''

def as_int(value,lo,hi):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not float(value).is_integer():return None
    n=int(value)
    return n if lo<=n<=hi else None

def normalize_profile(raw):
    if not isinstance(raw,dict) or not isinstance(raw.get('characters'),dict):
        raise ApiProblem('The API did not return character data. Check Wynncraft profile access rules.',120)
    if len(raw['characters'])>1000:raise ApiProblem('Character response exceeds the supported size.',120)
    chars={}
    for uid,ch in raw['characters'].items():
        uid=optional_uuid(uid)
        if not uid or not isinstance(ch,dict):continue
        profs={}
        source=ch.get('professions')
        if isinstance(source,dict):
            for name in (*PROFESSIONS,*GATHERING):
                p=source.get(name)
                if not isinstance(p,dict):continue
                lev=as_int(p.get('level'),1,132)
                xp=p.get('xpPercent')
                if isinstance(xp,bool) or not isinstance(xp,(int,float)) or not 0<=xp<=100:xp=None
                if lev is not None:profs[name]={'level':lev,'xpPercent':xp}
        chars[uid]={'uuid':uid,'type':str(ch.get('type') or 'Unknown')[:40],
                    'reskin':str(ch.get('reskin') or '')[:40],
                    'nickname':str(ch.get('nickname') or '')[:80],
                    'combatLevel':as_int(ch.get('level'),1,132),
                    'professions':{k:v for k,v in profs.items() if k in PROFESSIONS},
                    'gathering':{k:v for k,v in profs.items() if k in GATHERING}}
    if not chars:raise ApiProblem('No publicly accessible characters found.',120)
    return {'username':str(raw.get('username') or '')[:80],
            'playerUuid':optional_uuid(raw.get('uuid')),
            'activeCharacter':optional_uuid(raw.get('activeCharacter')),
            'characters':chars}

def fetch_profile(player,client=None):
    player=player_identifier(player)
    # The API requires a bare fullResult flag, not fullResult=true.
    req=Request(API+quote(player,safe='')+'?fullResult',
                headers={'Accept':'application/json','User-Agent':'WynnCompanion-ProfessionSync/0.2.0'})
    try:
        with (client.open(req.full_url,'PLAYER',timeout=9) if client else build_opener(NoRedirect()).open(req,timeout=9)) as response:
            raw=response.read(MAX_RESPONSE+1)
            if len(raw)>MAX_RESPONSE:raise ApiProblem('API response is too large.',120)
            try:obj=json.loads(raw.decode('utf-8'))
            except (ValueError,UnicodeError):raise ApiProblem('The Wynncraft API returned invalid JSON.',60)
            return normalize_profile(obj)
    except ApiCooldown as e:raise ApiProblem(str(e),e.delay)
    except HTTPError as e:
        if e.code==429:
            delays=[60]
            for k in ('Retry-After','RateLimit-Reset'):
                try:
                    seconds=int(e.headers.get(k,''))
                    if seconds>1_000_000_000:seconds-=int(time.time())
                    delays.append(max(0,seconds))
                except (ValueError,TypeError):pass
            raise ApiProblem('Wynncraft rate-limited the request. Sync will retry later.',max(delays))
        if e.code==300:raise ApiProblem('The username matches multiple players. Enter the exact player UUID.',120)
        if e.code==401:raise ApiProblem('Wynncraft rejected the API token. Check Settings.',120)
        if e.code==403:raise ApiProblem('The Wynncraft API denied access. Check account access rules.',120)
        if e.code==404:raise ApiProblem('Player not found. Verify the username or UUID.',120)
        raise ApiProblem(f'Wynncraft returned HTTP {e.code}. Retrying later.',60)
    except (URLError,TimeoutError,OSError) as e:
        raise ApiProblem('Could not reach the Wynncraft API. Check the network connection.',60) from e

def stage_profession(stage):
    return str(stage['profession']).lower()

def auto_closed(stages,levels):
    return {s['id'] for s in stages if stage_profession(s) in levels and s['end']<=levels[stage_profession(s)]}

def cart_signature(rows):
    return {str(e['key']):int(e['base']) for e in rows}

def base_supported(rows):
    sig=cart_signature(rows)
    return sig in (cart_signature(app.parse_cart(app.FULL)),cart_signature(app.parse_cart(app.EARLY)))

def defaults():
    return {'player':'','enabled':True,'autoRetire':True,'intervalSeconds':DEFAULT_INTERVAL,
            'profile':{},'selectedCharacter':'','boundCharacter':'','verifiedLevels':{},
            'lastChecked':0,'lastSuccess':0,'error':'','errorUntil':0}

class SyncedDashboard(BASE_DASHBOARD):
    """Extend the original Dashboard without changing its source or state format."""
    def __init__(self,path):
        super().__init__(path)
        saved=self.data.get('professionSync')
        self.data['professionSync']={**defaults(),**(saved if isinstance(saved,dict) else {})}
        self._sync_generation=0
        self._sync_busy=False
        self._next_attempt=0.0
        self._last_attempt=0.0
        self._sync_fetch=fetch_profile
        self._base_sig_cache=None
        self._base_ok_cache=False
        self._base_cap=0

    def _sync(self):return self.data['professionSync']

    def _auto_info(self):
        s=self._sync()
        # Use the exact original plan to avoid subtracting from a previously reduced
        # export or an unrelated collection of crafting materials.
        sig=cart_signature(self.data['cart'])
        if sig!=self._base_sig_cache:
            self._base_cap=117 if sig==cart_signature(app.parse_cart(app.FULL)) else 103 if sig==cart_signature(app.parse_cart(app.EARLY)) else 0
            self._base_ok_cache=bool(self._base_cap)
            self._base_sig_cache=sig
        bound=s.get('boundCharacter') and s.get('boundCharacter')==s.get('selectedCharacter')
        if not s.get('autoRetire') or not bound or not self._base_ok_cache:
            return set()
        verified=s.get('verifiedLevels',{})
        return auto_closed((stage for stage in app.PLAN if stage['end']<=self._base_cap),verified if isinstance(verified,dict) else {})

    # BEGIN WYNN_SYNC_COUNTDOWN_V1
    def _next_sync_delay_ms(self):
        # Called under self.lock by profession_report. All scheduler gates are
        # included, including a restored HTTP backoff after a server restart.
        s=self._sync()
        if not s.get('player') or not s.get('enabled') or self._sync_busy:
            return None
        now=time.monotonic()
        remaining=max(0.0, self._next_attempt-now,
                      self._last_attempt+MIN_INTERVAL-now if self._last_attempt else 0.0,
                      (s.get('errorUntil',0)-time.time()*1000)/1000)
        # Round up to the next millisecond, without changing the actual schedule.
        return int(remaining*1000 + 0.999999)
    # END WYNN_SYNC_COUNTDOWN_V1

    def profession_report(self):
        with self.lock:
            s=self._sync()
            profile=s.get('profile') or {};chars=profile.get('characters') or {}
            selected=chars.get(s.get('selectedCharacter')) or {}
            retired=self._auto_info()
            active=profile.get('activeCharacter','')
            mismatch=bool(active and s.get('selectedCharacter') and active!=s.get('selectedCharacter'))
            msg=''
            if s.get('selectedCharacter') and not self._base_ok_cache:
                msg='Auto-retirement is paused for this cart. Load the original 1–117 or 1–103 plan, not an already reduced export.'
            elif mismatch:
                msg='The selected character is not the API’s last active character. Verify that the live inventory belongs to the intended character.'
            status='working' if self._sync_busy else 'error' if s.get('error') else 'ready' if s.get('lastSuccess') else 'disconnected'
            return {'player':s.get('player',''),'enabled':bool(s.get('enabled')),
                    'nextSyncInMs':self._next_sync_delay_ms(),
                    'autoRetire':bool(s.get('autoRetire')),'intervalSeconds':s.get('intervalSeconds',DEFAULT_INTERVAL),
                    'username':profile.get('username',''),'playerUuid':profile.get('playerUuid',''),
                    'activeCharacter':active,'selectedCharacter':s.get('selectedCharacter',''),
                    'characters':[{'uuid':c['uuid'],'type':c['type'],'reskin':c['reskin'],'nickname':c['nickname'],
                                   'combatLevel':c['combatLevel'],'hasProfessions':bool(c['professions'])}
                                  for c in chars.values()],
                    'professions':copy.deepcopy(selected.get('professions',{})),
                    'verifiedLevels':copy.deepcopy(s.get('verifiedLevels',{})),
                    'lastChecked':s.get('lastChecked',0),'lastSuccess':s.get('lastSuccess',0),
                    'error':s.get('error',''),'status':status,'autoClosed':sorted(retired),
                    'cartSupported':self._base_ok_cache,'message':msg,
                    'lastKnown':bool(s.get('error')) or not s.get('enabled')}

    def report(self):
        with self.lock:
            auto=self._auto_info()
            original=self.data['closed']
            # Effective completion is transient. Never write API-closed stages into
            # the original user's manually closed list or invent craft records.
            self.data['closed']=list(dict.fromkeys([*original,*sorted(auto)]))
            try: result=super().report()
            finally:self.data['closed']=original
            for s in result.get('stages',[]):
                s['apiClosed']=s['id'] in auto
            result['professionSync']=self.profession_report()
            return result

    def record(self,p,source='Manual'):
        if p.get('stage') in self._auto_info():
            raise ValueError('This stage is complete according to Wynncraft. Pause auto-retirement to log it manually.')
        return super().record(p,source)

    def detect(self,counts,timestamp,cartpath):
        # Never infer a craft in a bracket already completed according to the API.
        if self.data.get('detection',{}).get('stage') in self._auto_info():
            self.prev=(counts,timestamp,cartpath)
            return
        return super().detect(counts,timestamp,cartpath)

    def refresh(self):
        try:super().refresh()
        finally:self._schedule()

    def _verified_from_selected(self):
        s=self._sync()
        char=s.get('profile',{}).get('characters',{}).get(s.get('selectedCharacter'),{})
        profs=char.get('professions',{})
        if not profs:return
        if s.get('boundCharacter')!=s.get('selectedCharacter'):
            s['verifiedLevels']={};s['boundCharacter']=s['selectedCharacter']
        for name,p in profs.items():
            if name in PROFESSIONS:
                # Levels should not decrease on a fixed character; retain the highest
                # confirmed level if an older cached payload is returned.
                s['verifiedLevels'][name]=max(s['verifiedLevels'].get(name,1),p['level'])

    def _schedule(self,force=False):
        with self.lock:
            s=self._sync();now=time.monotonic()
            if not s.get('player') or not s.get('enabled') or self._sync_busy:return False
            if now<self._last_attempt+MIN_INTERVAL and self._last_attempt:return False
            if not force and now<self._next_attempt:return False
            if time.time()*1000<s.get('errorUntil',0):return False
            self._sync_busy=True
            self._last_attempt=now
            generation=self._sync_generation;player=s['player']
            self._next_attempt=now+s['intervalSeconds']
        threading.Thread(target=self._query,args=(generation,player),daemon=True,name='Wynncraft profession sync').start()
        return True

    def _query(self,generation,player):
        try:
            profile=self._sync_fetch(player)
            error=None
        except Exception as e:
            profile=None; error=e if isinstance(e,ApiProblem) else ApiProblem('Wynncraft sync failed. Retrying later.',60)
        with self.lock:
            self._sync_busy=False
            s=self._sync()
            # A stale in-flight query must not overwrite a newly selected account.
            if generation!=self._sync_generation or s['player']!=player:return
            now=int(time.time()*1000)
            s['lastChecked']=now
            if error:
                s['error']=str(error)
                s['errorUntil']=now+max(error.delay,s['intervalSeconds'])*1000
                self._next_attempt=time.monotonic()+max(error.delay,s['intervalSeconds'])
            else:
                s['profile']=profile
                s['lastSuccess']=now
                s['error']=''
                s['errorUntil']=0
                self._verified_from_selected()
                self._next_attempt=max(time.monotonic(),self._last_attempt+s['intervalSeconds'])
            try:self.save()
            except OSError as e:print('Could not save profession sync state:',e,flush=True)

    def action(self,p):
        if not isinstance(p,dict):raise ValueError('Expected action object.')
        kind=p.get('action')
        with self.lock:
            if kind=='close_stage' and not p.get('closed') and p.get('stage') in self._auto_info():
                raise ValueError('The API confirms this bracket is complete. Turn off auto-retirement in Settings to reopen it.')
        if kind not in ('profession_connect','profession_select','profession_options','profession_sync_now'):
            return super().action(p)
        trigger=False
        with self.lock:
            s=self._sync()
            if kind=='profession_connect':
                player=player_identifier(p.get('player'))
                if player.lower()!=s.get('player','').lower():
                    self._sync_generation+=1
                    s['player']=player;s['profile']={};s['selectedCharacter']=''
                    s['lastChecked']=0;s['lastSuccess']=0;s['error']='';s['errorUntil']=0
                    self._next_attempt=0
                s['enabled']=True;trigger=True
            elif kind=='profession_select':
                character=optional_uuid(p.get('character'))
                chars=s.get('profile',{}).get('characters',{})
                if character not in chars:raise ValueError('Choose a character from the retrieved profile.')
                if not chars[character].get('professions'):raise ValueError('No public profession data for that character.')
                # Preserve one-character profiles and manual adjustments. A fresh state
                # file is required to change characters once manual progress exists.
                if s.get('boundCharacter') and character!=s['boundCharacter'] and (self.data['ledger'] or self.data['closed'] or self.data['manual']):
                    raise ValueError('This dashboard contains progress for a different character. Start a separate dashboard with --state for the other character.')
                if character!=s.get('selectedCharacter'):
                    self.data['detection']={'mode':'off','stage':'','ingredient':'','slots':6};self.data['pending']=[];self.prev=None
                s['selectedCharacter']=character
                self._verified_from_selected()
            elif kind=='profession_options':
                enabled=p.get('enabled')
                retire=p.get('autoRetire')
                if not isinstance(enabled,bool) or not isinstance(retire,bool):raise ValueError('Invalid sync options.')
                interval=app.integer(p.get('intervalSeconds',DEFAULT_INTERVAL),MIN_INTERVAL,3600)
                s['enabled']=enabled;s['autoRetire']=retire;s['intervalSeconds']=interval
                self._next_attempt=self._last_attempt+interval
                trigger=enabled
            elif kind=='profession_sync_now':
                if not s.get('player'):raise ValueError('Connect a player first.')
                if not s.get('enabled'):raise ValueError('Turn on automatic sync first.')
                trigger=True
            self.save()
        if trigger:self._schedule(force=True)
        return self.report()

class SyncedHandler(BASE_HANDLER):
    def do_GET(self):
        route=urlsplit(self.path).path
        if route not in ('/','/index.html','/profession-sync.js','/profession-sync.css','/api/professions'):
            return super().do_GET()
        if not self.allowed():return self.send_json({'error':'Local access only'},403)
        if route=='/api/professions':return self.send_json(self.server.dashboard.profession_report())
        if route in ('/','/index.html'):
            # Inject only additive assets; never rewrite Jersey's index.html.
            html=(app.ROOT/'web/index.html').read_text(encoding='utf-8')
            injection='<link rel="stylesheet" href="/profession-sync.css"><script src="/profession-sync.js" defer></script>'
            if '</head>' in html:html=html.replace('</head>',injection+'</head>',1)
            else:html=injection+html
            return self.send_bytes(html.encode(),'text/html; charset=utf-8')
        name=route.lstrip('/')
        mime='text/javascript; charset=utf-8' if name.endswith('.js') else 'text/css; charset=utf-8'
        return self.send_bytes((ROOT/'web'/name).read_bytes(),mime)
    def log_message(self,fmt,*args):
        if self.path.startswith('/api/professions'):return
        return super().log_message(fmt,*args)

def main():
    app.Dashboard=SyncedDashboard
    app.Handler=SyncedHandler
    print('Wynn Companion profession sync enabled (20-second default; no API token required).',flush=True)
    app.main()

if __name__=='__main__':main()
