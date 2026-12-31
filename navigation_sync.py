#!/usr/bin/env python3
"""Additive location lookup and a single local Wynntils compass request."""
import json, math, os, pathlib, threading, time, uuid
from urllib.parse import urlsplit, parse_qs, quote
from urllib.request import Request, build_opener
from urllib.error import HTTPError, URLError
import profession_sync as ps
import server as app

ROOT=pathlib.Path(__file__).resolve().parent
API='https://api.wynncraft.com/v3/'
TTL=3600
MAX=8_000_000
ITEMS={i['key']:i['name'] for s in app.PLAN for i in s['materials']+s['ingredients']}
# The API uses the same resource identifier for these differently named gathering materials.
AMBIGUOUS={'DERNIC','MOLTEN'}
SUFFIXES={'oil','meat','wood','plank','paper','ingot','gem','string','grain','grains'}

def coord(n,low,high):
    if isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or int(n)!=n or not low<=n<=high:
        raise ValueError('Invalid coordinates.')
    return int(n)
def coords(x,y,z):
    return {'x':coord(x,-100000,100000),'y':coord(y,-128,512),'z':coord(z,-100000,100000)}
def material_resource(name):
    parts=name.rsplit(' ',1)
    return parts[0].upper().replace(' ','_') if len(parts)==2 and parts[1].lower() in SUFFIXES else None
def gather_locations(raw,name):
    resource=material_resource(name)
    if not isinstance(raw,list):raise ValueError('Unexpected gathering-node response.')
    out=[]
    for n in raw:
        if not isinstance(n,dict) or str(n.get('resource','')).upper()!=resource:continue
        try:p=coords(n['x'],n['y'],n['z'])
        except (ValueError,KeyError):continue
        out.append({**p,'label':str(n.get('resource'))+' gathering node','source':'Wynncraft gathering map','level':n.get('level')})
    return out, ('The map shares this resource name across different professions. Verify the node type before gathering.' if resource in AMBIGUOUS else '')
def mob_drop_locations(item):
    out=[]
    mobs=item.get('droppedBy') or []
    if not isinstance(mobs,list):return out
    for mob in mobs[:2000]:
        if not isinstance(mob,dict):continue
        points=mob.get('coords') or []
        if not isinstance(points,list):continue
        for c in points[:2000]:
            if isinstance(c,dict):c=[c.get(k) for k in ('x','y','z')]+[c.get('radius')]
            if not isinstance(c,(list,tuple)) or len(c)<3:continue
            try:p=coords(*c[:3])
            except (ValueError,TypeError):continue
            out.append({**p,'label':str(mob.get('name') or 'Mob')[:100],'source':'Wynncraft ingredient drop data','radius':c[3] if len(c)>3 and isinstance(c[3],(int,float)) and not isinstance(c[3],bool) and math.isfinite(c[3]) else None})
            if len(out)>=20000:return out
    return out

def ingredient_locations(raw,name):
    if isinstance(raw,dict):raw=raw.get('results',list(raw.values()))
    if isinstance(raw,dict):raw=list(raw.values())
    if not isinstance(raw,list):raise ValueError('Unexpected item-search response.')
    out=[]
    for item in raw:
        if not isinstance(item,dict) or str(item.get('type','')).lower()!='ingredient':continue
        if app.normal(item.get('displayName',''))!=app.normal(name) and app.normal(item.get('internalName',''))!=app.normal(name):continue
        out.extend(mob_drop_locations(item))
    return out,''

def bounded_env(name,default,lo,hi):
    try:return max(lo,min(hi,int(os.environ.get(name,default))))
    except (TypeError,ValueError):return default

DENSITY_RADIUS=bounded_env('WYNN_NAV_DENSITY_RADIUS',48,8,256)
VERTICAL_TOLERANCE=bounded_env('WYNN_NAV_VERTICAL_TOLERANCE',16,0,128)

def rank_locations(locations,position,material,warning=''):
    """Rank actual distinct source positions by local density; no assumed drop rates."""
    # Keep exact individual coordinates selectable. Duplicate coordinates are
    # counted only once even if the API repeats them or lists several mobs there.
    rows={}
    for p in locations:
        key=(p['x'],p['y'],p['z'])
        if key in rows:
            old=rows[key]
            if not material:
                names=old['labels']
                if p['label'] not in names:names.append(p['label'])
            continue
        rows[key]={**p,'labels':[p['label']]}
    points=list(rows)
    radius=DENSITY_RADIUS
    vertical=VERTICAL_TOLERANCE
    # A spatial grid avoids a quadratic full-world comparison. The score counts
    # distinct positions inside the horizontal radius and vertical tolerance.
    buckets={}
    size_y=max(1,vertical+1)
    def cell(p):return (p[0]//radius,p[1]//size_y,p[2]//radius)
    for point in points:buckets.setdefault(cell(point),[]).append(point)
    def density(point):
        x,y,z=point;cx,cy,cz=cell(point)
        return sum(1 for dx in (-1,0,1) for dy in (-1,0,1) for dz in (-1,0,1)
                   for a,b,c in buckets.get((cx+dx,cy+dy,cz+dz),())
                   if abs(b-y)<=vertical and (a-x)**2+(c-z)**2<=radius**2)
    def dist(point):
        if position is None:return 0.0
        return math.hypot(point[0]-position['x'],point[2]-position['z'])
    scores={point:density(point) for point in points}
    # Highest number of nearby nodes/recorded drop positions first. Break ties
    # using travel distance if available, then stable coordinate order.
    ordered=sorted(points,key=lambda point:(-scores[point],dist(point),point))
    best=ordered[0] if ordered and not warning else None
    nearest=min(points,key=lambda point:(dist(point),-scores[point],point)) if points and position is not None and not warning else None
    # Pin both useful choices at the top without discarding alternate coordinates.
    pinned=list(dict.fromkeys(p for p in (best,nearest) if p is not None))
    ordered=pinned+[p for p in ordered if p not in pinned]
    results=[]
    for point in ordered:
        row=rows[point];labels=row.pop('labels')
        row['label']=' / '.join(labels)
        row['nearbyCount']=scores[point]
        row['distance']=round(dist(point)) if position is not None else None
        row['isBest']=point==best
        row['isNearest']=point==nearest
        results.append(row)
    return results, (ordered.index(best) if best is not None else None), (ordered.index(nearest) if nearest is not None else None)


class Lookup:
    def __init__(self,client=None):
        self.client=client;self.cache={};self.lock=threading.Lock();self.last={};self.blocked={}
    def fetch(self,path,bucket):
        with self.lock:
            now=time.time()
            if path in self.cache and now-self.cache[path][0]<TTL:return self.cache[path][1]
            if now<self.blocked.get(bucket,0):raise ValueError('Wynncraft rate limit or connection cooldown. Try again shortly.')
            delay=1.3-(now-self.last.get(bucket,0))
            if delay>0:time.sleep(delay)
            self.last[bucket]=time.time()
            req=Request(API+path,headers={'Accept':'application/json','User-Agent':'WynnCompanionNavigation/0.2.4'})
            try:
                with (self.client.open(req.full_url,bucket,timeout=12) if self.client else build_opener(ps.NoRedirect()).open(req,timeout=12)) as r:
                    data=r.read(MAX+1)
                    if len(data)>MAX:raise ValueError('Wynncraft data too large.')
                    raw=json.loads(data)
            except HTTPError as e:
                if e.code==404:raw=[]
                else:
                    self.blocked[bucket]=time.time()+60
                    raise ValueError(f'Wynncraft returned HTTP {e.code}. Try again later.')
            except (URLError,TimeoutError,OSError) as e:
                self.blocked[bucket]=time.time()+30
                raise ValueError('Could not reach Wynncraft location data.') from e
            self.cache[path]=(time.time(),raw)
            return raw

class Navigation:
    def __init__(self,dashboard):
        self.dashboard=dashboard;self.lookup=Lookup(getattr(dashboard,'api',None));self.lock=threading.Lock()
    def bridge_dir(self):
        with self.dashboard.lock:
            instance=self.dashboard.data.get('instance','')
        if not instance:return None
        live,_,_=app.instance_paths(instance)
        return live.parent
    def status(self):
        root=self.bridge_dir()
        default={'status':'offline','message':'Connect the Minecraft instance with Bridge 0.1.3.','position':None,'requestId':'','result':''}
        if not root:return default
        try:
            file=root/'navigation_status.json'
            if file.stat().st_size>8192:return default
            s=json.loads(file.read_text(encoding='utf-8'))
            if s.get('schemaVersion')!=1 or abs(time.time()*1000-s['timestamp'])>40_000:return default
            p=s.get('position')
            if not isinstance(p,dict) or any(not isinstance(p.get(k),(int,float)) or isinstance(p[k],bool) or not math.isfinite(p[k]) for k in ('x','y','z')):s['position']=None
            return s
        except (OSError,ValueError,KeyError,TypeError,AttributeError):return default
    def resolve(self,key):
        if not isinstance(key,str):raise ValueError('Unknown item.')
        if key in ITEMS:return ITEMS[key],None
        if key.startswith('INGREDIENT:'):
            for row in self.dashboard.substitutions().values():
                if row['key']==key:
                    catalog=getattr(self.dashboard,'ingredients',None)
                    return row['name'],catalog.item(row['catalogKey']) if catalog else None
        if key.startswith('material:'):
            catalog=getattr(self.dashboard,'materials',None)
            row=catalog.item(key) if catalog else None
            if not row:raise ValueError('Unknown crafting material.')
            return row['name'],row
        catalog=getattr(self.dashboard,'ingredients',None)
        row=catalog.item(key) if catalog else None
        if not row:raise ValueError('Unknown item; load the ingredient catalog first.')
        return row['name'],row
    def locations(self,key):
        name,row=self.resolve(key);material=key.startswith(('MATERIAL:','material:'))
        if key.startswith('material:'):
            if row['locations'] is None:
                self.dashboard.materials.nodes.ensure()
                raise ValueError('Gathering map is loading or unavailable. Wait for the Material finder to update.')
            loc,warning=row['locations'],row['warning']
        elif material and getattr(self.dashboard,'materials',None) and self.dashboard.materials.nodes.snapshot()['data'] is not None:
            # Reuse the finder map for shopping-list material requests when loaded.
            from material_catalog import identity
            material_row=self.dashboard.materials.item(identity(name))
            if material_row is not None:
                loc,warning=material_row['locations'],material_row['warning']
            else:
                raw=self.lookup.fetch('map/gathering-nodes','MAP');loc,warning=gather_locations(raw,name)
        elif row and row['locations']:
            loc,warning=row['locations'],''
        else:
            raw=self.lookup.fetch('map/gathering-nodes','MAP') if material else self.lookup.fetch('item/search/'+quote(name,safe=''),'ITEMS')
            loc,warning=(gather_locations(raw,name) if material else ingredient_locations(raw,name))
        s=self.status();position=s.get('position') if s.get('status')=='ready' else None
        results,best,nearest=rank_locations(loc,position,material,warning)
        return {'item':name,'key':key,'locations':results,'total':len(results),'warning':warning,'nearestAvailable':nearest is not None,'bestIndex':best,'nearestIndex':nearest,'densityRadius':DENSITY_RADIUS,'verticalTolerance':VERTICAL_TOLERANCE,'densityMetric':'gathering nodes' if material else 'recorded drop locations','bridge':s}
    def place(self,p):
        key=p.get('key')
        name,_=self.resolve(key)
        target=coords(p.get('x'),p.get('y'),p.get('z'))
        with self.lock:
            root=self.bridge_dir();s=self.status()
            if not root or s.get('status')!='ready':raise ValueError(s.get('message','Bridge is not ready.'))
            # Only known plan/catalog item and three bounded integers are written; no arbitrary commands.
            rid=str(uuid.uuid4())
            app.atomic_json(root/'navigation_request.json',{'schemaVersion':1,'id':rid,'timestamp':int(time.time()*1000),**target,'label':name})
            return {'requestId':rid,'status':'queued',**target}

class Handler(ps.SyncedHandler):
    def nav(self):
        # Real server has a single dashboard; instantiate once under its lock.
        with self.server.dashboard.lock:
            if not hasattr(self.server,'navigation'):self.server.navigation=Navigation(self.server.dashboard)
            return self.server.navigation
    def do_GET(self):
        u=urlsplit(self.path);route=u.path
        if route not in ('/','/index.html','/navigation.js','/navigation.css','/api/navigation/status','/api/navigation/locations'):
            return super().do_GET()
        if not self.allowed():return self.send_json({'error':'Local access only'},403)
        try:
            if route=='/api/navigation/status':return self.send_json(self.nav().status())
            if route=='/api/navigation/locations':return self.send_json(self.nav().locations(parse_qs(u.query).get('key',[''])[0]))
            if route in ('/','/index.html'):
                html=(app.ROOT/'web/index.html').read_text(encoding='utf-8')
                assets='<link rel="stylesheet" href="/profession-sync.css"><script src="/profession-sync.js" defer></script><link rel="stylesheet" href="/navigation.css"><script src="/navigation.js" defer></script>'
                html=html.replace('</head>',assets+'</head>',1) if '</head>' in html else assets+html
                return self.send_bytes(html.encode(),'text/html; charset=utf-8')
            name=route.lstrip('/')
            return self.send_bytes((ROOT/'web'/name).read_bytes(),'text/javascript; charset=utf-8' if name.endswith('.js') else 'text/css; charset=utf-8')
        except (ValueError,TypeError,KeyError,OSError) as e:return self.send_json({'error':str(e)},400)
    def do_POST(self):
        if urlsplit(self.path).path!='/api/navigation/place':return super().do_POST()
        if not self.allowed():return self.send_json({'error':'Local access only'},403)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.send_json({'error':'JSON required'},415)
        try:
            n=app.integer(self.headers.get('Content-Length','0'),1,4096)
            p=json.loads(self.rfile.read(n))
            if not isinstance(p,dict):raise ValueError('Expected JSON object.')
            return self.send_json(self.nav().place(p))
        except (ValueError,TypeError,KeyError,OSError) as e:return self.send_json({'error':str(e)},400)
    def log_message(self,fmt,*args):
        if self.path.startswith('/api/navigation/status'):return
        return super().log_message(fmt,*args)

if __name__=='__main__':
    ps.SyncedHandler=Handler
    ps.main()
