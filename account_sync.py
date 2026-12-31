#!/usr/bin/env python3
"""Account-wide planning on top of the existing Wynn Companion navigation and profession sync."""
from __future__ import annotations
import collections
import copy
import json
import pathlib
import time
import uuid
from urllib.parse import urlsplit

import server as app
from crafting_plan import project
import profession_sync as ps
import navigation_sync as nav

ROOT=pathlib.Path(__file__).resolve().parent
BASE_DASHBOARD=ps.SyncedDashboard
BASE_HANDLER=nav.Handler
ITEMS=app.parse_cart(app.FULL)
ITEM_KEYS={e['key'] for e in ITEMS}
PROF_NAMES={str(s['profession']).lower():s['profession'] for s in app.PLAN}
MAX_SELECTED=100
ACCOUNT_KEY='accountPlanningV1'

def character_label(c):
    return (c.get('nickname') or c.get('reskin') or c.get('type') or 'Character') + (
        ' · Lv. '+str(c['combatLevel']) if c.get('combatLevel') is not None else '')+' · '+c['uuid'][:8]

def character_plan(levels,ledger,closed,replacements=None):
    """Use the shared immutable guide projection for the account view."""
    logs=collections.defaultdict(list)
    for log in ledger:
        if log.get('stage') in app.STAGES:logs[log['stage']].append(log)
    auto=ps.auto_closed(app.PLAN,levels)
    manual=set(closed);effective=manual|auto
    totals=collections.Counter();stages=[]
    for s in app.PLAN:
        view,_,names=project(s,logs[s['id']],s['id'] in effective,(replacements or {}).get(s['id']))
        totals.update(view['remaining'])
        stages.append({**view,'apiClosed':s['id'] in auto,'manualClosed':s['id'] in manual,'itemNames':names})
    return totals,stages,sum(x['count'] for ls in logs.values() for x in ls)

class AccountDashboard(BASE_DASHBOARD):
    def __init__(self,path):
        super().__init__(path)
        # No migration/rewriting of existing cart, ledger or primary character.
        if not isinstance(self.data.get(ACCOUNT_KEY),dict):self.data[ACCOUNT_KEY]={}

    def _account_context(self):
        s=self._sync()
        profile=s.get('profile') or {}
        # Use the canonical public player UUID rather than a mutable username.
        account=ps.optional_uuid(profile.get('playerUuid'))
        chars=profile.get('characters') or {}
        chars={k:v for k,v in chars.items() if isinstance(v,dict) and ps.optional_uuid(k)==k}
        return account,chars

    def _account_data(self,account):
        return self.data[ACCOUNT_KEY].setdefault(account,{'selected':None,'characters':{},'stockOverrides':{}})

    def _char_data(self,account,cid):
        return self._account_data(account)['characters'].setdefault(cid,{'levels':{},'ledger':[],'closed':[]})

    def _capture_levels(self):
        account,chars=self._account_context()
        if not account:return
        s=self._sync()
        for cid,char in chars.items():
            profs=char.get('professions') or {}
            if not profs and cid not in self._account_data(account)['characters']:continue
            levels=self._char_data(account,cid)['levels']
            for name,p in profs.items():
                if name in ps.PROFESSIONS:
                    level=ps.as_int(p.get('level'),1,132)
                    if level is not None:levels[name]=max(level,levels.get(name,1))
            if cid==s.get('boundCharacter'):
                for name,level in s.get('verifiedLevels',{}).items():
                    if name in ps.PROFESSIONS and ps.as_int(level,1,132) is not None:
                        levels[name]=max(level,levels.get(name,1))

    def _verified_from_selected(self):
        super()._verified_from_selected()
        self._capture_levels()

    def _selection(self,account,chars):
        a=self._account_data(account)
        eligible=[cid for cid,c in chars.items() if c.get('professions') or
                  a['characters'].get(cid,{}).get('levels')]
        selection=a.get('selected')
        if selection is None:return eligible[:MAX_SELECTED]
        return [cid for cid in selection if cid in eligible][:MAX_SELECTED]

    def _logs_for(self,account,cid):
        c=self._char_data(account,cid)
        primary=cid==self._sync().get('boundCharacter')
        legacy=self.data['ledger'] if primary else []
        legacy_closed=self.data['closed'] if primary else []
        return c,primary,legacy+c['ledger'],list(dict.fromkeys(legacy_closed+c['closed']))

    def _stock(self,account,key):
        # One visible bridge snapshot for the entire account. Do NOT multiply
        # accountBank, inventory, characterBank or miscellaneous stock by characters.
        lc=self.data.get('lastCounts',{}).get(key)
        shared=int(lc.get('accountBank',0)) if lc else 0
        inv=int(lc.get('inventory',0)) if lc else 0
        bank=int(lc.get('characterBank',0)) if lc else 0
        misc=int(lc.get('miscBucket',0)) if lc else 0
        visible=shared+inv+bank+misc
        overrides=self._account_data(account)['stockOverrides']
        override=key in overrides
        return {'sharedBank':shared,'visibleInventory':inv,'visibleCharacterBank':bank,'visibleMisc':misc,
                'observed':lc is not None,'gameTotal':visible,'onHand':overrides[key] if override else visible,
                'manual':override}

    def account_report(self,detail=''):
        with self.lock:
            account,chars=self._account_context()
            s=self._sync()
            if not account:
                return {'ready':False,'message':'Connect a Wynncraft player with public character data in Settings first.',
                        'characters':[],'selected':[],'rows':[],'summary':{},'detail':None}
            self._capture_levels()
            selected=self._selection(account,chars)
            result_rows={e['key']:{**e,'required':0,'breakdown':[]} for e in ITEMS}
            people=[]
            details=None
            bound=s.get('boundCharacter')
            for cid,char in chars.items():
                c,primary,logs,closed=self._logs_for(account,cid)
                levels=c['levels']
                public=bool(char.get('professions'))
                available=public or bool(levels)
                info={'id':cid,'label':character_label(char),'type':char.get('type',''),
                      'active':cid==s.get('profile',{}).get('activeCharacter'),'primary':primary,
                      'eligible':available,'selected':cid in selected,'public':public,
                      'levels':copy.deepcopy(levels),'missingProfessions':[p for p in ps.PROFESSIONS if p not in levels],
                      'remaining':None,'closedStages':None,'loggedCrafts':None}
                if available:
                    req,stages,logged=character_plan(levels,logs,closed,self.substitutions() if primary else None)
                    for stage in stages:
                        for key,name in stage['itemNames'].items():
                            if key not in result_rows:
                                typ,tier,id=key.split(':',2)
                                result_rows[key]={'key':key,'id':id,'type':typ,'tier':int(tier),'name':name,'base':0,'required':0,'breakdown':[]}
                    info.update(remaining=sum(req.values()),closedStages=sum(x['closed'] for x in stages),loggedCrafts=logged)
                    if cid in selected:
                        for key,n in req.items():
                            if n:
                                result_rows[key]['required']+=n
                                result_rows[key]['breakdown'].append({'character':cid,'required':n})
                    if cid==detail:
                        # Primary character's original ledger is edited in the existing
                        # tracker; account-local records remain separately undoable.
                        details={'character':cid,'label':info['label'],'primary':primary,'stages':stages,
                                 'ledger':list(reversed(c['ledger']))[:100],
                                 'legacyLoggedCrafts':sum(x['count'] for x in self.data['ledger']) if primary else 0}
                people.append(info)
            rows=[]
            for key,row in result_rows.items():
                stock=self._stock(account,key)
                row.update(stock)
                row['needed']=max(0,row['required']-stock['onHand'])
                row['complete']=row['needed']==0
                # Retain already-completed item rows so the checklist can demote them.
                rows.append(row)
            remaining=sum(x['required'] for x in rows)
            needed=sum(x['needed'] for x in rows)
            warnings=[]
            if self.live.get('status')!='live':
                warnings.append('Stock is last-known or unavailable; check the Minecraft connection.')
            if not self.live.get('bankCacheAvailable') or self.live.get('bankCachePossiblyIncomplete'):
                warnings.append('Bank cache is missing or may be incomplete. Visit bank pages in-game.')
            if not bound and (self.data['ledger'] or self.data['closed']):
                warnings.append('Existing craft history is not bound to a character. Choose its original character in Settings; no history is assumed here.')
            if bound and bound not in chars and (self.data['ledger'] or self.data['closed']):
                warnings.append('Original craft history belongs to a different or unavailable character; it was not attributed to this account.')
            if any(x['selected'] and x['missingProfessions'] for x in people):
                warnings.append('Missing profession levels are conservatively planned from level 1.')
            if any(x['selected'] and not x['public'] for x in people):
                warnings.append('Some selected characters use previously confirmed levels; fresh public levels are unavailable.')
            if s.get('error') or not s.get('enabled'):
                warnings.append('Profession levels are last known; check the API sync status.')
            if len([x for x in people if x['eligible']])>MAX_SELECTED:
                warnings.append('Select at most '+str(MAX_SELECTED)+' characters at once.')
            return {'ready':True,'player':s.get('profile',{}).get('username') or s.get('player'),
                    'account':account,'characters':people,'selected':selected,'rows':rows,'detail':details,
                    'summary':{'characters':len(selected),'required':remaining,'needed':needed,
                               'covered':remaining-needed,'outstanding':sum(x['needed']>0 for x in rows),
                               'loggedCrafts':sum(x['loggedCrafts'] or 0 for x in people if x['selected'])},
                    'stockStatus':self.live.get('status','offline'),'stockAt':self.data.get('lastLiveAt',0),
                    'lastSuccess':s.get('lastSuccess',0),'warnings':warnings}

    def account_action(self,p):
        if not isinstance(p,dict):raise ValueError('Expected account action.')
        with self.lock:
            account,chars=self._account_context()
            # Reject stale browser mutations after switching the connected player account.
            if not account or p.get('account')!=account:raise ValueError('The connected account changed. Refresh the account view.')
            a=self._account_data(account)
            action=p.get('action')
            cid=ps.optional_uuid(p.get('character'))
            if action=='select':
                ids=p.get('selected')
                eligible={k for k,c in chars.items() if c.get('professions') or a['characters'].get(k,{}).get('levels')}
                if not isinstance(ids,list) or len(ids)>MAX_SELECTED or any(not isinstance(k,str) or k not in eligible for k in ids):
                    raise ValueError('Select valid characters (maximum 100).')
                a['selected']=list(dict.fromkeys(ids))
            elif action in ('stock','use_live'):
                key=p.get('key')
                if key not in ITEM_KEYS and key not in {s['key'] for s in self.substitutions().values()}:raise ValueError('Unknown plan item.')
                if action=='stock':a['stockOverrides'][key]=app.integer(p.get('value'))
                else:a['stockOverrides'].pop(key,None)
            elif action in ('log','close','undo'):
                if cid not in chars or not (chars[cid].get('professions') or a['characters'].get(cid,{}).get('levels')):
                    raise ValueError('Choose a character with confirmed public profession data.')
                c,primary,logs,closed=self._logs_for(account,cid)
                if action=='undo':
                    log=next((x for x in c['ledger'] if x['id']==p.get('id')),None)
                    if not log:raise ValueError('Account craft log not found.')
                    c['ledger'].remove(log)
                else:
                    if primary:raise ValueError('Use the existing Crafting tracker for the original bound character.')
                    stage=app.STAGES.get(p.get('stage'))
                    if stage is None:raise ValueError('Select a crafting bracket.')
                    api_closed=stage['id'] in ps.auto_closed([stage],c['levels'])
                    if action=='close':
                        value=p.get('closed')
                        if not isinstance(value,bool):raise ValueError('Invalid completion status.')
                        if not value and api_closed:raise ValueError('The API confirms this bracket is complete.')
                        if value and stage['id'] not in c['closed']:c['closed'].append(stage['id'])
                        elif not value and stage['id'] in c['closed']:c['closed'].remove(stage['id'])
                    else:
                        if api_closed or stage['id'] in closed:raise ValueError('This bracket is complete.')
                        n=app.integer(p.get('count'),1,1000000)
                        slots=app.integer(p.get('slots',6),0,6)
                        ingredient=str(p.get('ingredient') or '')
                        if slots and not ingredient:raise ValueError('Select an ingredient or use zero slots.')
                        req=app.recipe_inputs(stage,ingredient,slots)
                        consumed={k:app.integer(v*n) for k,v in req.items()}
                        c['ledger'].append({'id':uuid.uuid4().hex,'stage':stage['id'],'count':n,'slots':slots,
                                            'ingredient':ingredient,'consumed':consumed,'time':int(time.time()*1000),
                                            'source':'Manual account tracker'})
            else:raise ValueError('Unknown account action.')
            self.save()
            return self.account_report(ps.optional_uuid(p.get('detail')))

    def action(self,p):
        # Do not silently migrate account-local history into the original single-
        # character tracker. Existing settings can still select other unused chars.
        if isinstance(p,dict) and p.get('action')=='profession_select':
            with self.lock:
                account,_=self._account_context()
                cid=ps.optional_uuid(p.get('character'))
                if account and cid and cid!=self._sync().get('boundCharacter'):
                    c=self._account_data(account)['characters'].get(cid,{})
                    if c.get('ledger') or c.get('closed'):
                        raise ValueError('This character already has its separate account crafting history. Use Account plan → Character progress to edit it.')
                return super().action(p)
        return super().action(p)

class AccountHandler(BASE_HANDLER):
    def send_bytes(self,body,content_type,code=200):
        # Preserve the navigation handler, its assets, and customized index.
        if code==200 and content_type.startswith('text/html') and urlsplit(self.path).path in ('/','/index.html'):
            injection=b'<link rel="stylesheet" href="/account-sync.css"><script src="/account-sync.js" defer></script>'
            body=body.replace(b'</head>',injection+b'</head>',1) if b'</head>' in body else injection+body
        # Reuse the original best/closest/exact dialog on account rows without
        # changing its saved asset or creating another navigation implementation.
        if code==200 and urlsplit(self.path).path=='/navigation.js':
            anchor=b'  function decorate(){'
            if body.count(anchor)==1:
                hook=b'''  document.addEventListener('wynn-account-beacon', event => {
    const item=event.detail;
    if(item && typeof item.key==='string' && typeof item.name==='string') open(item);
  });
  document.documentElement.dataset.wynnAccountBeacon='true';
'''
                body=body.replace(anchor,hook+anchor,1)
        return super().send_bytes(body,content_type,code)
    def do_GET(self):
        from urllib.parse import parse_qs
        u=urlsplit(self.path)
        if u.path not in ('/api/account','/account-sync.js','/account-sync.css'):
            return super().do_GET()
        if not self.allowed():return self.send_json({'error':'Local access only'},403)
        try:
            if u.path=='/api/account':
                return self.send_json(self.server.dashboard.account_report(ps.optional_uuid(parse_qs(u.query).get('character',[''])[0])))
            return self.send_bytes((ROOT/'web'/u.path.lstrip('/')).read_bytes(),
                                   'text/javascript; charset=utf-8' if u.path.endswith('.js') else 'text/css; charset=utf-8')
        except (OSError,ValueError,KeyError,TypeError) as e:return self.send_json({'error':str(e)},400)
    def do_POST(self):
        if urlsplit(self.path).path!='/api/account':return super().do_POST()
        if not self.allowed():return self.send_json({'error':'Local access only'},403)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.send_json({'error':'JSON required'},415)
        try:
            n=app.integer(self.headers.get('Content-Length','0'),1,100000)
            return self.send_json(self.server.dashboard.account_action(json.loads(self.rfile.read(n))))
        except (ValueError,TypeError,KeyError) as e:return self.send_json({'error':str(e)},400)
        except OSError as e:return self.send_json({'error':str(e)},500)
    def log_message(self,fmt,*args):
        if self.path.startswith('/api/account'):return
        return super().log_message(fmt,*args)

if __name__=='__main__':
    # The original application still owns its one existing public API scheduler.
    ps.SyncedDashboard=AccountDashboard
    ps.SyncedHandler=AccountHandler
    ps.main()
