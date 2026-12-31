"""Crafting-material finder: independent reference list + shared item and map metadata."""
import re
import content_sources as cs
import navigation_sync as nav
import server as app

# Reference minimum gathering levels and paired outputs, from the official
# Wynncraft Wiki gathering profession tables. All three quality tiers share nodes.
# https://wynncraft.wiki.gg/wiki/{Mining,Woodcutting,Farming,Fishing}
LEVELS=(1,10,20,30,40,50,60,70,80,90,100,105,110,115)
GROUPS={
    'mining':('Copper Granite Gold Sandstone Iron Silver Cobalt Kanderstone Diamond Molten Voidstone Dernic Titanium Cinnabar',('Ingot','Gem')),
    'woodcutting':('Oak Birch Willow Acacia Spruce Jungle Dark Light Pine Avo Sky Dernic Maple Redwood',('Plank','Paper')),
    'farming':('Wheat Barley Oat Malt Hops Rye Millet Decay Rice Sorghum Hemp Dernic Jute Heather',('String','Grains')),
    'fishing':('Gudgeon Trout Salmon Carp Icefish Piranha Koi Gylia Bass Molten Starfish Dernic Sturgeon Mahseer',('Oil','Meat')),
}
USES={
    'ingot':('weaponsmithing','armouring','tailoring'), 'gem':('jeweling',),
    'plank':('weaponsmithing','woodworking'), 'paper':('armouring','scribing'),
    'string':('tailoring','woodworking'), 'grains':('cooking','alchemism'),
    'oil':('woodworking','jeweling','alchemism','scribing'), 'meat':('cooking',),
}
KIND={s.lower():p for p,(_,suffixes) in GROUPS.items() for s in suffixes}
# Explicit resource-name aliases. Generic shared names remain ambiguous even
# when the API reports a placement type, since NODE/WALL/CORNER is not a profession.
SPECIFIC={
    ('DERNIC','mining'):('DERNIC_ORE',),('DERNIC','woodcutting'):('DERNIC_WOOD','DERNIC_LOG'),
    ('DERNIC','farming'):('DERNIC_SEED',),('DERNIC','fishing'):('DERNIC_FISH',),
    ('MOLTEN','mining'):('MOLTEN_ORE',),('MOLTEN','fishing'):('MOLTEN_EEL',),
    ('DECAY','farming'):('DECAY_ROOTS','DECAY_ROOT'),('GYLIA','fishing'):('GYLIA_FISH',),
}

def material_parts(name):
    parts=name.strip().rsplit(' ',1)
    if len(parts)!=2:return None
    suffix={'wood':'plank','grain':'grains'}.get(parts[1].lower(),parts[1].lower())
    if suffix not in KIND:return None
    return parts[0],suffix

def identity(name):
    p=material_parts(name)
    return 'material:'+app.normal(p[0]+' '+p[1]) if p else 'material:'+app.normal(name)

def clean(s):return s.strip()[:180] if isinstance(s,str) else ''
def valid_level(v):return v if type(v) is int and 1<=v<=200 else None

def tier(v):
    if type(v) is int and 1<=v<=3:return v
    if isinstance(v,str):
        match=re.fullmatch(r'(?:tier[_ -]?|material[_ -]?)?([1-3])',v.strip().lower())
        if match:return int(match[1])
    return None

def metadata(name):
    part=material_parts(name)
    if not part:return '', '', '', [], []
    base,suffix=part
    return app.normal(base).upper(),KIND[suffix],suffix,list(USES[suffix]),[base+' Wood'] if suffix=='plank' else [base+' Grain'] if suffix=='grains' else []

def references():
    rows={}
    for profession,(resources,suffixes) in GROUPS.items():
        for base,lv in zip(resources.split(),LEVELS,strict=True):
            for suffix in suffixes:
                name=base+' '+suffix
                resource,_,kind,uses,aliases=metadata(name)
                key=identity(name)
                rows[key]={'key':key,'name':name,'resource':resource,'profession':profession,'materialType':kind,
                           'usedBy':uses,'aliases':aliases,'tiers':[1,2,3],'level':lv,'wiki':profession.title(),'officialItem':False}
    return rows

REFERENCE=references()

def normalize_materials(doc):
    # Wynncraft v3.6 returns material quality in tier/chances (TIER_1...TIER_3).
    # Group quality variants by material output, without multiplying node counts.
    raw=doc.get('results',doc) if isinstance(doc,dict) else doc
    values=raw.items() if isinstance(raw,dict) else (('',x) for x in raw) if isinstance(raw,list) else ()
    rows={}
    for fallback,item in values:
        if not isinstance(item,dict) or str(item.get('type','')).lower()!='material':continue
        name=clean(item.get('displayName') or item.get('name') or fallback)
        if not name:continue
        key=identity(name)
        if key=='material:':continue
        resource,profession,kind,uses,aliases=metadata(name)
        req=item.get('requirements');req=req if isinstance(req,dict) else {}
        lv=valid_level(req.get('level',item.get('level')))
        chances=item.get('chances')
        ts={v for k in chances for v in [tier(k)] if v is not None} if isinstance(chances,dict) else set()
        t=tier(item.get('materialTier',item.get('tier')))
        if t:ts.add(t)
        if key in rows:
            old=rows[key]
            old['tiers']=sorted(set(old['tiers'])|ts)
            if name!=old['name'] and name not in old['aliases']:old['aliases'].append(name)
            continue
        rows[key]={'key':key,'name':name,'resource':resource,'profession':profession,'materialType':kind,
                   'usedBy':uses,'aliases':aliases,'tiers':sorted(ts),'level':lv,'wiki':profession.title() or 'Crafting Materials','officialItem':True}
    return rows

def normalize_nodes(raw):
    if not isinstance(raw,list):raise ValueError('Unexpected gathering-node response.')
    index={}
    for node in raw:
        if not isinstance(node,dict):continue
        resource=clean(node.get('resource'))
        if not resource:continue
        key=app.normal(resource).upper()
        try:p=nav.coords(node['x'],node['y'],node['z'])
        except (ValueError,KeyError,TypeError):continue
        level=valid_level(node.get('level'))
        index.setdefault(key,[]).append({**p,'label':resource+' gathering node','source':'Wynncraft gathering map','level':level})
    if not index:raise ValueError('No usable gathering nodes returned.')
    return index

def points_for(row,index):
    if index is None:return None,''
    resource=row.get('resource','')
    if not resource:return [],'The gathering resource is not identified by the material name.'
    specific=SPECIFIC.get((resource,row['profession']),())
    exact=[p for k in specific for p in index.get(k,[])]
    if resource in nav.AMBIGUOUS:
        if exact:return exact,''
        generic=index.get(resource,[])
        return generic,('The gathering map uses a shared resource name across professions. Verify the node type in-game; automatic best/closest selection is disabled.' if generic else '')
    return list(index.get(resource,[]))+exact,''

class MaterialCatalog:
    def __init__(self,api,items):
        self.items=items
        self.nodes=cs.Source(lambda:normalize_nodes(api.get('map/gathering-nodes','MAP',limit=24_000_000)),3600)
    def rows(self,item_data):
        # A documented, complete reference list remains usable during API downtime.
        rows={k:dict(v) for k,v in REFERENCE.items()}
        for key,v in (item_data or {}).items():
            if not key.startswith('material:'):continue
            if key in rows:
                base=rows[key]
                rows[key]={**v,'level':base['level'],'tiers':base['tiers'],
                           'aliases':sorted(set(base['aliases']+v['aliases']+[base['name']])-{v['name']})}
            else:rows[key]=dict(v)
        return rows
    def report(self):
        self.items.source.ensure();self.nodes.ensure()
        it=self.items.source.snapshot();nodes=self.nodes.snapshot()
        rows=[]
        for row in self.rows(it['data']).values():
            points,warning=points_for(row,nodes['data'])
            rows.append({**row,'sourceCount':len({(v['x'],v['y'],v['z']) for v in points}) if points is not None else None,
                         'warning':warning})
        rows.sort(key=lambda x:(x['name'].casefold(),x['key']))
        return {'loaded':True,'data':rows,'total':len(rows),'version':f"{it['version']}:{nodes['version']}",
                'busy':it['busy'] or nodes['busy'],'itemError':it['error'],'nodeError':nodes['error'],
                'itemsChecked':it['checked'],'nodesChecked':nodes['checked'],'nodesLoaded':nodes['data'] is not None}
    def item(self,key):
        it=self.items.source.snapshot()
        row=self.rows(it['data']).get(key)
        if not row:return None
        nodes=self.nodes.snapshot()
        points,warning=points_for(row,nodes['data'])
        return {**row,'locations':points,'warning':warning}
