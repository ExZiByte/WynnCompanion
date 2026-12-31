"""Server-validated substitution previews; the bundled cart and craft history stay intact."""
from __future__ import annotations
import copy
import hashlib
import json
import math
import pathlib
import server as app
from crafting_plan import project

def aliases(row):
    return {app.normal(row.get('name','')),app.normal(row.get('internalName',''))}-{''}

def profession(value):
    name=app.normal(value)
    return {'armoring':'armouring','jewelling':'jeweling','jewelry':'jeweling'}.get(name,name)

def positive(value,label):
    if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not 0<value<=1e12:
        raise ValueError(f'Enter a positive {label}.')
    return value

def candidate(d,catalog_key,stage,floor):
    row=d.ingredients.item(catalog_key)
    if not row:raise ValueError('Load the official ingredient catalog and select an ingredient.')
    if type(row.get('level')) is not int or not 0<=row['level']<=floor or profession(stage['profession']) not in {profession(p) for p in row.get('professions',[])}:
        raise ValueError('This ingredient is not verified as usable for the selected recipe level and profession.')
    name=row['name'];a=aliases(row)
    # Match existing cart keys by exact normalized aliases, never fuzzy names.
    known={i['key']:i['name'] for s in app.PLAN for i in s['ingredients']}
    known.update({e['key']:e['name'] for e in d.data['cart'] if e['type']=='INGREDIENT'})
    for v in d.substitutions().values():known[v['key']]=v['name']
    hits=[k for k,n in known.items() if app.normal(n) in a or k.split(':',2)[2] in a]
    if len(hits)>1:raise ValueError('Multiple cart items match this ingredient; substitution would be ambiguous.')
    key=hits[0] if hits else 'INGREDIENT:0:'+app.normal(name)
    if not app.normal(name):raise ValueError('Ingredient has no usable cart identifier.')
    raw=d.ingredients.source.snapshot()['data'] or {}
    if any(other_key!=catalog_key and other_key.startswith('ingredient:') and (aliases(other)&a) for other_key,other in raw.items()):
        raise ValueError('Multiple official ingredient entries share this name or identifier.')
    return key,name,row

def preview(d,p):
    current=d.report()
    cap=d.optimizer_cap()
    if not cap:raise ValueError('Substitution is available only in independent mode with the original bundled 1–117 or 1–103 cart.')
    sid=p.get('stage')
    stage=app.STAGES.get(sid)
    if not stage or stage['end']>cap:raise ValueError('Select a bracket within the active plan.')
    old=next(s for s in current['stages'] if s['id']==sid)
    if old['closed']:raise ValueError('This bracket is already complete.')
    sync=current.get('professionSync',{})
    if d.optimizer_owner()!='local' and sync.get('selectedCharacter')!=d.optimizer_owner():
        raise ValueError('Select the character bound to this crafting plan before changing it.')
    previous=d.substitutions().get(sid)
    if previous and previous.get('locked'):raise ValueError('Unlock this bracket before changing it.')
    floor=app.integer(p.get('floor'),stage['start'],stage['end']-1)
    # A higher recipe within a bracket may be used only after unlocking it.
    level=sync.get('professions',{}).get(profession(stage['profession']),{}).get('level')
    if floor>stage['start'] and (not isinstance(level,int) or level<floor):
        raise ValueError('Choose the bracket’s starting recipe or a higher recipe confirmed unlocked by profession sync.')
    # The optimizer uses the guide recipe/material quantities only. Require
    # explicit acknowledgement if experimenting with a different recipe level.
    if floor!=stage['start'] and p.get('sameMaterialCosts') is not True:
        raise ValueError('Confirm that this recipe uses the same Tier 1 material inputs as the guide.')
    key,name,row=candidate(d,p.get('ingredient'),stage,floor)
    slots=app.integer(p.get('slots',6),1,6)
    mode=p.get('estimateMode','manual')
    if mode=='measured':
        if slots!=6:raise ValueError('Saved XP samples are for six identical ingredients only.')
        m=p.get('measurement')
        if not isinstance(m,dict):raise ValueError('Record or enter a valid sample first.')
        sample_n=app.integer(m.get('crafts'),1,100000)
        sample_xp=positive(m.get('xp'),'sample XP')
        target=positive(p.get('targetXP'),'remaining XP')
        n=app.integer(math.ceil(target/(sample_xp/sample_n)),1,1000000)
        xp_per_craft=sample_xp/sample_n
    elif mode=='manual':
        n=app.integer(p.get('crafts'),1,1000000);target=None;xp_per_craft=None
    else:raise ValueError('Unknown craft estimation method.')
    replacement={'key':key,'catalogKey':row['key'],'name':name,'floor':floor,'slots':slots,
                 'remainingCrafts':n,'anchorLogged':old['logged'],'estimateMode':mode,
                 'targetXP':target,'xpPerCraft':xp_per_craft,'locked':False}
    logs=[x for x in d.data['ledger'] if x['stage']==sid]
    projected,_,names=project(stage,logs,False,replacement)
    old_remaining=old['remaining'];new_remaining=projected['remaining']
    current_rows={x['key']:x for x in current['rows']}
    changes=[]
    for k in sorted(old_remaining.keys()|new_remaining.keys()):
        before=old_remaining.get(k,0);after=new_remaining.get(k,0)
        if not before and not after:continue
        r=current_rows.get(k)
        total=r['remaining'] if r else 0
        total_after=max(0,total-before+after)
        live=d.data['lastCounts'].get(k)
        observed=k in d.data['manual'] or live is not None
        have=d.data['manual'].get(k,live['total'] if live else 0)
        changes.append({'key':k,'name':r['name'] if r else names.get(k,k),'type':k.split(':',1)[0],
                        'before':before,'after':after,'totalBefore':total,'totalAfter':total_after,
                        'onHand':have if observed else None,
                        'neededBefore':max(0,total-have),'neededAfter':max(0,total_after-have)})
    result={'stage':sid,'owner':d.optimizer_owner(),'cap':cap,'replacement':replacement,
            'craftsBefore':old.get('remainingCrafts',max(0,old['crafts']-old['logged'])),
            'craftsAfter':n,'changes':changes,'currentLevel':level,
            'warning':'Estimates only: XP per craft varies. API completion and craft logs update outstanding work; within-bracket XP is not converted automatically.'}
    # Stock, ledger or an existing replacement changing between preview and
    # apply must not silently make the displayed differences inaccurate.
    payload={**result,'prior':previous,'ledger':[x['id'] for x in logs]}
    result['token']=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return result

def track_in_bridge(d,replacement):
    """Append one lookup entry only to the verified independent companion file.
    Never touch the WynnExtras cart, arbitrary configured external paths, or GUI.
    Return an honest status; lack of bridge access does not invalidate a plan.
    """
    if not d.data.get('instance') or not d.data.get('lastCartPath'):
        return 'Connect the game and wait for independent tracking, then retry live tracking.'
    live,_,_=app.instance_paths(d.data['instance'])
    expected=live.parent/'tracked_items.json'
    observed=pathlib.Path(d.data['lastCartPath'])
    try:
        if observed.resolve()!=expected.resolve() or expected.is_symlink() or not expected.is_file():
            return 'Automatic registration requires the standard independent tracked_items.json file; use a manual count for now.'
        doc=app.read_json(expected)
        app.parse_cart(doc)
        entries=doc['entries']
        key=replacement['key']
        if any(app.key(e)==key and app.integer(e.get('requiredAmount'),0)>0 for e in entries):
            return 'Already registered for independent bridge counting.'
        if len(entries)>=5000:raise ValueError('Independent tracking list is full.')
        # Required amount is a nonzero lookup sentinel. The dashboard owns the
        # actual requirements; neither this number nor the list is imported.
        doc['entries']=[e for e in entries if app.key(e)!=key]
        doc['entries'].append({'id':key.split(':',2)[2],'displayName':replacement['name'],
                               'type':'INGREDIENT','materialTier':0,'source':'Manual','requiredAmount':1})
        # Preserve a copy before the first automatic append.
        backup=expected.with_name('tracked_items.before-optimizer.json')
        if not backup.exists():
            with backup.open('xb') as f:f.write(expected.read_bytes())
        app.atomic_json(expected,doc)
        return 'Registered for live inventory/bank counting; wait for the next bridge poll.'
    except (OSError,ValueError,TypeError,KeyError) as e:
        return 'Could not register the independent tracking entry: '+str(e)

def stop_stage_detection(d,sid):
    if d.data['detection'].get('stage')==sid:
        d.data['detection']={'mode':'off','stage':'','ingredient':'','slots':6}
    d.prev=None
    # Suggestions for the old recipe cannot be confirmed using its replacement.
    d.data['pending']=[p for p in d.data['pending'] if p.get('stage')!=sid]

def action(d,p):
    with d.lock:
        if not isinstance(p,dict):raise ValueError('Expected ingredient plan action.')
        kind=p.get('action')
        if kind=='preview':return preview(d,p)
        if p.get('owner')!=d.optimizer_owner():raise ValueError('The selected character changed. Open the bracket again.')
        if not d.optimizer_cap():raise ValueError('Load the original bundled cart in independent mode.')
        sid=p.get('stage')
        if sid not in app.STAGES or app.STAGES[sid]['end']>d.optimizer_cap():raise ValueError('Unknown crafting bracket.')
        root=d.data.setdefault('ingredientSubstitutionsV1',{}).setdefault(d.optimizer_owner(),{'stages':{},'undo':{}})
        stages=root['stages'];undo=root['undo']
        old=stages.get(sid)
        if kind=='apply':
            result=preview(d,p)
            if p.get('token')!=result['token']:raise ValueError('The preview changed. Refresh it before applying.')
            undo[sid]=copy.deepcopy(old)
            stages[sid]=result['replacement']
            stages[sid]['trackingNote']=track_in_bridge(d,stages[sid])
            stop_stage_detection(d,sid)
        elif kind=='restore':
            if not old:raise ValueError('This bracket already uses the original guide.')
            if old.get('locked'):raise ValueError('Unlock this bracket before restoring it.')
            undo[sid]=copy.deepcopy(old);stages.pop(sid,None);stop_stage_detection(d,sid)
        elif kind=='undo':
            if sid not in undo:raise ValueError('There is no previous plan for this bracket.')
            if old and old.get('locked'):raise ValueError('Unlock this bracket before undoing it.')
            previous=undo.pop(sid)
            if previous is None:stages.pop(sid,None)
            else:stages[sid]=previous
            stop_stage_detection(d,sid)
        elif kind=='track':
            if not old:raise ValueError('Apply a substitution first.')
            old['trackingNote']=track_in_bridge(d,old)
        elif kind=='lock':
            if not old or type(p.get('locked')) is not bool:raise ValueError('Select a substituted bracket and a lock status.')
            old['locked']=p['locked']
        else:raise ValueError('Unknown ingredient plan action.')
        d.save()
        return d.report()

def status(d):
    root=d.data.get('ingredientSubstitutionsV1',{}).get(d.optimizer_owner(),{})
    cap=d.optimizer_cap()
    return {'owner':d.optimizer_owner(),'cap':cap,'supported':bool(cap),
            'active':len(d.substitutions()),'undoStages':sorted(root.get('undo',{})),
            'suspended':len(root.get('stages',{}))-len(d.substitutions())}
