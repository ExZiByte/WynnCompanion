"""All ingredients from Wynncraft's public item database, independently of the shopping plan."""
import hashlib
import re

import content_sources as cs
import navigation_sync as nav
from material_catalog import normalize_materials

def clean(value,limit=180):
    return value.strip()[:limit] if isinstance(value,str) else ''

def unwrap(doc):
    if isinstance(doc,dict):
        doc=doc.get('results',doc)
    if isinstance(doc,list):
        return (('',v) for v in doc)
    if isinstance(doc,dict):
        return doc.items()
    raise ValueError('Unexpected Wynncraft item database response.')

def ingredient_tier(value):
    if type(value) is int and 0<=value<=3:return value
    if isinstance(value,str):
        s=value.lower().strip()
        m=re.fullmatch(r'(?:ingredient[_ -]?|tier[_ -]?)?([0-3])(?:[_ -]?stars?)?',s)
        if m:return int(m[1])
    return None

def level(value):
    return value if type(value) is int and 0<=value<=200 else None

def normalize(doc,allow_empty=False):
    rows={}
    for fallback,item in unwrap(doc):
        if not isinstance(item,dict) or str(item.get('type','')).lower()!='ingredient':continue
        name=clean(item.get('displayName') or item.get('name') or fallback)
        identity=clean(item.get('internalName') or fallback or name,240)
        if not name or not identity:continue
        ident='ingredient:'+hashlib.sha256(identity.encode()).hexdigest()[:32]
        requirements=item.get('requirements')
        if not isinstance(requirements,dict):requirements={}
        professions=requirements.get('professions',requirements.get('skills',item.get('professions',item.get('skills',[]))))
        if isinstance(professions,dict):professions=list(professions)
        elif isinstance(professions,str):professions=[professions]
        if not isinstance(professions,list):professions=[]
        professions=sorted(set(clean(x,40) for x in professions if clean(x,40)))
        tier=ingredient_tier(item.get('ingredientTier',item.get('tier')))
        lv=level(requirements.get('level',item.get('level')))
        points=nav.mob_drop_locations(item)
        # Exact verified drop points only. Do not invent shops, quest locations or rates.
        rows[ident]={'key':ident,'name':name,'internalName':identity,'tier':tier,'level':lv,
                     'professions':professions,'locations':points,'sourceCount':len({(p['x'],p['y'],p['z']) for p in points})}
    if not rows and not allow_empty:raise ValueError('No ingredients returned from Wynncraft.')
    return rows

class Catalog:
    def __init__(self,api):
        self.api=api
        self.source=cs.Source(self.fetch,3600)
    def fetch(self):
        raw=self.api.get('item/database?fullResult','ITEMS',limit=48_000_000)
        # FullResult is documented to bypass pagination. Never present a partial
        # catalog as complete if a server instead returns a paginated response.
        if isinstance(raw,dict) and isinstance(raw.get('controller'),dict):
            ctrl=raw['controller']
            # API controller reports pages / count, if present. Fall back to
            # normal paginated GET only for a clearly declared multi-page result.
            pages=ctrl.get('pages')
            count=ctrl.get('count')
            results=raw.get('results')
            if type(pages) is int and pages>1 and type(count) is int and isinstance(results,(list,dict)) and len(results)<count:
                raise ValueError('Wynncraft returned a partial catalog instead of fullResult.')
        return {**normalize(raw),**normalize_materials(raw)}
    def report(self):
        self.source.ensure();s=self.source.snapshot()
        data=s['data']
        rows=sorted(({k:v for k,v in row.items() if k!='locations'} for key,row in data.items() if key.startswith('ingredient:')),key=lambda x:(x['name'].casefold(),x['key'])) if data else []
        return {**s,'data':rows,'loaded':data is not None,'total':len(rows)}
    def item(self,key):
        data=self.source.snapshot()['data'] or {}
        return data.get(key) if isinstance(key,str) and key.startswith('ingredient:') else None
