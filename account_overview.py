"""Account overview from the existing profile sync and explicit local storage captures.

No extra Wynncraft requests, game commands, or WynnExtras cart changes. Legacy
bridge exports cover tracked crafting items, NOT arbitrary inventory contents.
"""
from __future__ import annotations

import copy
import time

import profession_sync as ps
import server as app

FIELDS=('inventory','accountBank','characterBank','miscBucket')
STATE_VERSION=1
MAX_CAPTURE_ROWS=5000
MAX_CACHE_BYTES=24_000_000


def now_ms():
    return int(time.time()*1000)


def read_bridge(path, now):
    """Read the real exported counts, not shopping requirements/manual overrides."""
    doc=app.read_json(path)
    if not isinstance(doc,dict) or doc.get('schemaVersion')!=1 or doc.get('status')!='live':
        raise ValueError('Wait until the bridge has a live inventory snapshot in a Wynncraft world.')
    stamp=app.integer(doc.get('timestamp'),0,10**15)
    poll=app.integer(doc.get('pollIntervalMs',10000),1000,120000)
    if stamp>now+5000 or now-stamp>max(15000,poll*2+5000):
        raise ValueError('The bridge snapshot is stale. Wait for the next bridge poll.')
    if not isinstance(doc.get('entries'),list) or not 1<=len(doc['entries'])<=MAX_CAPTURE_ROWS:
        raise ValueError('No supported tracked-item counts in the bridge.')
    bank=doc.get('includeBankCounts',True) is True and doc.get('bankCacheAvailable') is True
    rows={}
    for row in doc['entries']:
        if not isinstance(row,dict):raise ValueError('Invalid bridge row.')
        k=app.key(row)
        if k in rows:raise ValueError('Duplicate tracked item in bridge.')
        vals={f:app.integer(row[f]) for f in FIELDS}
        if app.integer(row['total'])!=sum(vals.values()):raise ValueError('Inconsistent storage counts in bridge.')
        typ,tier,_=k.split(':',2)
        rows[k]={'name':str(row.get('displayName') or row.get('id') or k)[:240],
                 'type':typ,'tier':int(tier),'inventory':vals['inventory'],
                 'accountBank':vals['accountBank'] if bank else None,
                 'characterBank':vals['characterBank'] if bank else None,
                 'miscBucket':vals['miscBucket'] if bank else None}
    return {'timestamp':stamp,'bankAvailable':bank,
            'bankIncomplete':bank and doc.get('bankCachePossiblyIncomplete') is not False,
            'pollIntervalMs':poll,'rows':rows}


def part(sample, fields):
    return {'timestamp':sample['timestamp'],'bankAvailable':sample['bankAvailable'],
            'bankIncomplete':sample['bankIncomplete'],
            'rows':{k:{f:r[f] for f in ('name','type','tier',*fields)} for k,r in sample['rows'].items()}}


def amount(snap, field):
    if not snap:return None
    values=[r.get(field) for r in snap['rows'].values()]
    return sum(values) if values and all(type(v) is int for v in values) else None


def summary(snap, fields):
    if not snap:return None
    return {'timestamp':snap['timestamp'],'bankIncomplete':snap['bankIncomplete'],
            'trackedTypes':len(snap['rows']),
            **{f:amount(snap,f) for f in fields}}


class AccountOverview:
    def __init__(self,dashboard):
        self.d=dashboard
        self.path=dashboard.path.with_name(dashboard.path.stem+'-account-storage.json')
        self.cache={'version':STATE_VERSION,'accounts':{}}
        self.error=''
        try:
            import json
            if self.path.is_file():
                if self.path.stat().st_size>MAX_CACHE_BYTES:raise ValueError('Large snapshot cache')
                raw=json.loads(self.path.read_text(encoding='utf-8'))
                if raw.get('version')!=STATE_VERSION or not isinstance(raw.get('accounts'),dict):raise ValueError('Invalid snapshot cache')
                self.cache=raw
        except (OSError,ValueError,TypeError,AttributeError):
            self.error='Storage cache could not be read. Existing file was preserved; rename it before capturing again.'

    def context(self):
        s=self.d._sync()
        p=s.get('profile') or {}
        instance=self.d.data.get('instance','')
        bridge=app.instance_paths(instance)[0].resolve() if instance else None
        owner=ps.optional_uuid(p.get('playerUuid'))
        # Isolate profiles and game instances; never use the selected character as
        # proof of who is actually logged into the game.
        key=owner+'|'+str(bridge) if owner and bridge else None
        return s,p,bridge,key

    def current(self,bridge):
        if not bridge:return None,'Connect Jersey’s Minecraft instance in Settings.'
        try:return read_bridge(bridge,now_ms()),''
        except FileNotFoundError:return None,'Waiting for the local bridge. Join a Wynncraft world.'
        except (OSError,ValueError,KeyError,TypeError) as e:return None,str(e) if isinstance(e,ValueError) else 'Could not read the local bridge snapshot.'

    def capture_reason(self,s,p,key,current):
        if self.error:return self.error
        if not key:return 'Sync your Wynncraft account and connect Minecraft first.'
        if not current:return 'Wait for fresh bridge counts.'
        if not s.get('enabled') or s.get('error') or not s.get('lastSuccess'):
            return 'Resume a successful profile sync before assigning local storage.'
        if now_ms()-s['lastSuccess']>max(300000,3*s.get('intervalSeconds',120)*1000):
            return 'Profile data is old. Wait for the next API sync.'
        active=p.get('activeCharacter','')
        if not active or active not in p.get('characters',{}):
            return 'Wynncraft has not reported an active character yet.'
        return ''

    def capture(self,payload):
        with self.d.lock:
            s,p,bridge,key=self.context()
            current,detail=self.current(bridge)
            reason=self.capture_reason(s,p,key,current)
            if reason:raise ValueError(detail if not current and detail else reason)
            cid=payload.get('character')
            if payload.get('confirm') is not True or cid!=p.get('activeCharacter') or payload.get('playerUuid')!=p.get('playerUuid'):
                raise ValueError('Confirm the current account and API-active character, not the selected tracker character.')
            if payload.get('timestamp')!=current['timestamp']:
                raise ValueError('A new bridge poll arrived. Review the updated snapshot and capture again.')
            # One shared bank per account+instance, one saved character record per UUID.
            # Unknown/export-disabled bank counts must not erase a previously captured shared bank.
            updated=copy.deepcopy(self.cache)
            account=updated['accounts'].setdefault(key,{'characters':{},'shared':None})
            if len(account['characters'])>=120 and cid not in account['characters']:
                raise ValueError('Storage cache already contains 120 characters for this account.')
            character=account['characters'].setdefault(cid,{})
            character['inventory']=part(current,('inventory',))
            if current['bankAvailable']:
                # Legacy count service does not identify the owner/page of
                # character-bank stacks. Keep this single cache separate;
                # never treat it as a per-character bank snapshot.
                account['shared']=part(current,('accountBank',))
                account['unassignedBank']=part(current,('characterBank','miscBucket'))
            import json
            if len(json.dumps(updated,ensure_ascii=False,indent=2).encode('utf-8'))+1>MAX_CACHE_BYTES:
                raise ValueError('Storage cache is full. Back up the local account-storage JSON before clearing it.')
            app.atomic_json(self.path,updated)
            self.cache=updated
            return {'message':'Saved the confirmed character inventory and available bank counts.',
                    'character':cid,'timestamp':current['timestamp']}

    def report(self):
        with self.d.lock:
            s,p,bridge,key=self.context()
            current,detail=self.current(bridge)
            account=self.cache['accounts'].get(key,{}) if key else {}
            saved=account.get('characters',{})
            shared=account.get('shared')
            unassigned_bank=account.get('unassignedBank')
            chars=p.get('characters',{})
            completion=self.d._completion_chars if self.d._completion_status()['available'] else {}
            result=[]
            locations=[]
            def location(id,label,snapshot,field):
                if snapshot:
                    locations.append({'id':id,'label':label,'timestamp':snapshot['timestamp'],
                                      'bankIncomplete':snapshot['bankIncomplete'] if field!='inventory' else False,
                                      'rows':[{'key':k,'name':r['name'],'type':r['type'],'tier':r['tier'],'count':r[field]} for k,r in snapshot['rows'].items()]})
            location('shared','Shared account bank',shared,'accountBank')
            location('bank-cache','Character-bank cache / owner unknown',unassigned_bank,'characterBank')
            location('misc-cache','Other storage cache / unclassified',unassigned_bank,'miscBucket')
            for cid,char in chars.items():
                cache=saved.get(cid,{})
                inv=cache.get('inventory')
                done=completion.get(cid,{})
                profs=char.get('professions',{})
                label=(char.get('nickname') or char.get('reskin') or char.get('type') or 'Character')+' · '+cid[:8]
                result.append({**char,'label':label,'active':cid==p.get('activeCharacter'),
                    'craftingUnlocked':sum(profs.get(prof,{}).get('level',0)>=117 for prof in ps.PROFESSIONS) if all(prof in profs for prof in ps.PROFESSIONS) else None,
                    'completion':{'quests':len(done['quests']) if isinstance(done.get('quests'),list) else None,
                                  'discoveries':done.get('discoveries'),'caves':done.get('caves'),
                                  'worldEvents':done.get('worldEvents'),'lootruns':done.get('lootruns'),
                                  'raids':(done.get('raids') or {}).get('total'),'dungeons':(done.get('dungeons') or {}).get('total')},
                    'inventory':summary(inv,('inventory',))})
                location(cid+':inventory',label+' / inventory',inv,'inventory')
                # Misc bucket may contain other storage or overlaps. Do not attribute
                # it to the character or include it in account totals.
            if current:
                location('current:inventory','Current bridge / unassigned inventory',current,'inventory')
                if current['bankAvailable']:
                    location('current:shared','Current bridge / account bank cache',current,'accountBank')
                    location('current:bank','Current bridge / unassigned character bank cache',current,'characterBank')
                    location('current:misc','Current bridge / other or unclassified storage',current,'miscBucket')
            return {'playerUuid':p.get('playerUuid',''),'username':p.get('username',''),
                    'activeCharacter':p.get('activeCharacter',''),'profileChecked':s.get('lastSuccess',0),
                    'profileError':s.get('error',''),'profilePaused':not s.get('enabled'),
                    'characters':result,'craftingProfessions':list(ps.PROFESSIONS),'gatheringProfessions':list(ps.GATHERING),
                    'shared':summary(shared,('accountBank',)),
                    'unassignedBank':summary(unassigned_bank,('characterBank','miscBucket')),
                    'current':summary(current,FIELDS),'bridgeMessage':detail,
                    'captureReason':self.capture_reason(s,p,key,current),
                    'locations':locations,'scope':'tracked-crafting-items-only'}
