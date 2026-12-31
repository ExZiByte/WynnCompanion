#!/usr/bin/env python3
"""Local Wynn Companion server. Python standard library only."""
from __future__ import annotations
import argparse, collections, copy, json, os, pathlib, re, threading, time, unicodedata, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from crafting_plan import project
ROOT=pathlib.Path(__file__).resolve().parent
PLAN=json.loads((ROOT/'data/plan.json').read_text())
STAGES={x['id']:x for x in PLAN}
FULL=json.loads((ROOT/'data/full-cart.json').read_text())
EARLY=json.loads((ROOT/'data/cart-1-103.json').read_text())
MAX=2_000_000_000

def normal(s): return re.sub(r'[^a-z0-9]+','_',unicodedata.normalize('NFKC',str(s)).lower()).strip('_')
def integer(v, lo=0, hi=MAX):
    if isinstance(v,bool): raise ValueError('Enter a whole number.')
    try: n=int(v)
    except (ValueError,TypeError,OverflowError): raise ValueError('Enter a whole number.')
    if isinstance(v,float) and v!=n or n<lo or n>hi: raise ValueError(f'Enter a whole number from {lo:,} to {hi:,}.')
    return n
def key(e):
    typ=str(e.get('type','')).upper()
    tier=integer(e.get('materialTier',0),0,3)
    if typ not in ('MATERIAL','INGREDIENT'): raise ValueError('Unsupported entry type.')
    if typ=='INGREDIENT': tier=0
    elif tier==0: raise ValueError('Material tier must be 1–3.')
    name=normal(e.get('id') or e.get('displayName',''))
    if not name: raise ValueError('Missing item ID.')
    return f'{typ}:{tier}:{name}'
def parse_cart(doc):
    if not isinstance(doc,dict) or doc.get('schemaVersion',1)!=1 or not isinstance(doc.get('entries'),list): raise ValueError('Expected a WynnExtras cart JSON with schemaVersion 1 and entries.')
    if len(doc['entries'])>5000: raise ValueError('Cart has too many entries.')
    rows={}
    for e in doc['entries']:
        if not isinstance(e,dict): raise ValueError('Invalid cart entry.')
        k=key(e); n=integer(e.get('requiredAmount'),0)
        if n==0: continue
        typ,tier,id=k.split(':',2)
        if k not in rows:
            rows[k]={'key':k,'id':id,'name':str(e.get('displayName') or id)[:240],'type':typ,'tier':int(tier),'base':0}
        rows[k]['base']=integer(rows[k]['base']+n)
    return sorted(rows.values(),key=lambda x:(x['name'].casefold(),x['type'],x['tier']))
def atomic_json(path,doc):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    os.replace(tmp,path)
def read_json(path):
    if path.stat().st_size>8_000_000: raise ValueError('File exceeds 8 MB.')
    return json.loads(path.read_text(encoding='utf-8'))
def discover():
    home=pathlib.Path.home()
    pats=['.local/share/PrismLauncher/instances/*/.minecraft','.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances/*/.minecraft','.local/share/PrismLauncher/instances/*/minecraft','.minecraft','.local/share/multimc/instances/*/.minecraft','.local/share/ModrinthApp/profiles/*','.var/app/com.modrinth.ModrinthApp/data/ModrinthApp/profiles/*']
    found=[]
    for pattern in pats:
        for p in home.glob(pattern):
            if (p/'config/wynnextras').is_dir() or (p/'config/wynncompanion').is_dir():
                s=str(p.resolve())
                if s not in found: found.append(s)
    return sorted(found)
def instance_paths(value):
    p=pathlib.Path(value).expanduser()
    if p.name=='shopping_list_cart.json':
        return p.parent.parent.parent/'wynncompanion/live.json', p, p.parent.parent.parent
    if p.name=='live.json': return p,None,p.parent.parent
    if (p/'.minecraft/config').is_dir(): p=p/'.minecraft'
    if (p/'minecraft/config').is_dir(): p=p/'minecraft'
    config=p if p.name=='config' else p/'config'
    return config/'wynncompanion/live.json',None,config

def recipe_inputs(stage, ingredient, slots):
    req={i['key']:i['perCraft'] for i in stage['materials']}
    if ingredient and slots:
        if ingredient not in [i['key'] for i in stage['ingredients']]: raise ValueError('Ingredient not in this stage.')
        req[ingredient]=slots
    return req

class Dashboard:
    def __init__(self,path):
        self.path=pathlib.Path(path); self.lock=threading.RLock()
        self.data={'version':1,'cart':parse_cart(FULL),'cartName':'All professions · 1–117','mode':'import','manual':{},'ledger':[],'closed':[],'instance':'','detection':{'mode':'off','stage':'','ingredient':'','slots':6},'pending':[],'lastCounts':{},'lastCartPath':'','lastLiveAt':0}
        if self.path.is_file():
            try:
                saved=read_json(self.path)
                if saved.get('version')==1: self.data.update(saved)
            except (OSError,ValueError): print('Could not read saved dashboard state; using initial list.')
        self.live={'status':'offline','message':'Connect a Minecraft instance or import a cart.','bankCacheAvailable':False,'bankCachePossiblyIncomplete':False}
        self.prev=None; self.last_sample=None; self.last_file_cart=None; self.revision=0
        self._guide_signatures={cap:{e['key']:e['base'] for e in parse_cart(doc)} for cap,doc in ((117,FULL),(103,EARLY))}
        self.plan_totals=collections.Counter()
        for s in PLAN:
            for i in s['materials']+s['ingredients']: self.plan_totals[i['key']]+=i['total']
    def optimizer_owner(self):
        # Bound character UUID remains available through temporary API failures.
        sync=self.data.get('professionSync',{})
        return sync.get('boundCharacter') or 'local'
    def optimizer_cap(self):
        if self.data.get('mode')!='import':return 0
        signature={e['key']:e['base'] for e in self.data['cart']}
        return next((cap for cap,sig in self._guide_signatures.items() if signature==sig),0)
    def substitutions(self):
        cap=self.optimizer_cap()
        if not cap:return {}
        state=self.data.get('ingredientSubstitutionsV1',{}).get(self.optimizer_owner(),{})
        return {k:v for k,v in state.get('stages',{}).items() if k in STAGES and STAGES[k]['end']<=cap}
    def recipe_stage(self,stage):
        if stage not in STAGES:return None
        s=STAGES[stage];replacement=self.substitutions().get(stage)
        if not replacement:return s
        return {**s,'ingredients':[{'key':replacement['key'],'name':replacement['name'],'perCraft':replacement['slots']}]}
    def validate_recipe(self,stage,ingredient,slots):
        replacement=self.substitutions().get(stage)
        if replacement and (ingredient!=replacement['key'] or slots!=replacement['slots']):
            raise ValueError('Use the selected ingredient and slot count, or change/restore the crafting plan first.')
        return recipe_inputs(self.recipe_stage(stage),ingredient,slots)
    def save(self):
        atomic_json(self.path,self.data); self.revision+=1
    def use_cart(self,rows,name):
        changed=self.data['cart']!=rows
        self.data['cart']=rows; self.data['cartName']=name
        if changed:
            self.data['detection']={'mode':'off','stage':'','ingredient':'','slots':6};self.data['pending']=[];self.prev=None
    def connect(self,path):
        self.data['instance']=str(pathlib.Path(path).expanduser().resolve()) if path.strip() else ''
        self.prev=None; self.last_sample=None; self.last_file_cart=None
        self.data['lastCounts']={}; self.data['lastLiveAt']=0; self.data['lastCartPath']=''
        self.data['pending']=[]
        self.live={'status':'waiting','message':'Waiting for a valid game snapshot.','bankCacheAvailable':False,'bankCachePossiblyIncomplete':False}
    def refresh(self):
        with self.lock:
            instance=self.data['instance']
            if not instance: return
            livefile, explicit_cart, config=instance_paths(instance)
            cartpath=explicit_cart
            try:
                doc=read_json(livefile)
                if not isinstance(doc,dict) or doc.get('schemaVersion')!=1: raise ValueError('Unsupported bridge snapshot.')
                fresh=abs(time.time()*1000-integer(doc.get('timestamp'),0,10**15))<15000
                status=doc.get('status','error') if fresh else 'stale'
                self.live={'status':status,'message':str(doc.get('message','') if fresh else 'Bridge snapshot is old; last known counts are shown.'),'bankCacheAvailable':bool(doc.get('bankCacheAvailable',False)),'bankCachePossiblyIncomplete':bool(doc.get('bankCachePossiblyIncomplete',False)),'path':str(livefile)}
                if doc.get('cartPath'): cartpath=pathlib.Path(doc['cartPath'])
                if status=='live' and not isinstance(doc.get('entries'),list): raise ValueError('Bridge did not provide entries.')
                if status=='live':
                    sample=(str(livefile),doc['timestamp'])
                    if sample==self.last_sample: return
                    rows=parse_cart(doc)
                    counts={}
                    for e in doc['entries']:
                        k=key(e)
                        counts[k]={field:integer(e.get(field,0)) for field in ('inventory','accountBank','characterBank','miscBucket','total')}
                        if counts[k]['total']!=sum(counts[k][f] for f in ('inventory','accountBank','characterBank','miscBucket')): raise ValueError('Inconsistent count in bridge.')
                    cp=str(doc.get('cartPath',''))
                    if self.data['lastCartPath'] and self.data['lastCartPath']!=cp:
                        self.prev=None; self.data['pending']=[]
                    self.data['lastCartPath']=cp
                    if self.data['mode']=='follow': self.use_cart(rows,'WynnExtras · live cart')
                    self.detect(counts,doc['timestamp'],cp)
                    self.data['lastCounts']=counts; self.data['lastLiveAt']=doc['timestamp']; self.last_sample=sample
                    self.save(); return
                # Non-live status must not generate crafting detections.
                if status not in ('updating',): self.prev=None
            except FileNotFoundError:
                self.live={'status':'file-only','message':'Bridge not found; shopping list file can still be followed.','path':str(livefile),'bankCacheAvailable':False,'bankCachePossiblyIncomplete':False}
                self.prev=None
            except (OSError,ValueError,KeyError,TypeError) as e:
                self.live={'status':'error','message':f'Cannot read bridge: {e}','bankCacheAvailable':False,'bankCachePossiblyIncomplete':False}
                self.prev=None
            if self.data['mode']=='follow':
                if cartpath is None:
                    carts=list(config.glob('wynnextras/*/shopping_list_cart.json'))
                    if len(carts)==1: cartpath=carts[0]
                    elif len(carts)>1:
                        self.live['message']='Multiple player carts found; select the exact shopping_list_cart.json file or wait for the bridge.'
                if cartpath:
                    try:
                        sig=(str(cartpath),cartpath.stat().st_mtime_ns)
                        if sig!=self.last_file_cart:
                            self.use_cart(parse_cart(read_json(cartpath)), 'WynnExtras · saved cart')
                            self.last_file_cart=sig; self.save()
                    except (OSError,ValueError) as e: self.live['message']=f'Saved cart unavailable: {e}'
    def detect(self,counts,timestamp,cartpath):
        d=self.data['detection']; prev=self.prev
        self.prev=(counts,timestamp,cartpath)
        if d['mode']=='off' or not prev or prev[2]!=cartpath or timestamp-prev[1]>15000 or timestamp<=prev[1] or d['stage'] in self.data['closed']: return
        old=prev[0]
        stage=self.recipe_stage(d['stage'])
        if not stage:return
        try:req=self.validate_recipe(d['stage'],d['ingredient'],d['slots'])
        except ValueError:return
        if any(k not in counts or k not in old for k in req): return
        ratios=[]
        for k,n in req.items():
            a,b=old[k],counts[k]
            if any(a[f]!=b[f] for f in ('accountBank','characterBank','miscBucket')): return
            drop=a['inventory']-b['inventory']
            if drop<=0 or drop%n: return
            ratios.append(drop//n)
        if len(set(ratios))!=1 or not 1<=ratios[0]<=1000: return
        # Reject additional decreases in tracked items, which usually flag a transfer/bulk action.
        if any(k not in req and old[k]['inventory']>counts[k]['inventory'] for k in old.keys() & counts.keys()):return
        p={'id':uuid.uuid4().hex,'stage':d['stage'],'ingredient':d['ingredient'],'slots':d['slots'],'count':ratios[0],'time':timestamp}
        if d['mode']=='auto': self.record(p,'Inferred from inventory')
        else: self.data['pending'].append(p); self.data['pending']=self.data['pending'][-100:]
    def record(self,p,source='Manual'):
        stage=self.recipe_stage(p.get('stage'))
        if stage is None: raise ValueError('Select a crafting stage.')
        if stage['id'] in self.data['closed']: raise ValueError('Reopen this stage before logging more crafts.')
        n=integer(p.get('count'),1,1000000)
        slots=integer(p.get('slots',6),0,6); ingredient=str(p.get('ingredient') or '')
        if slots and not ingredient: raise ValueError('Select an ingredient or choose 0 slots.')
        req=self.validate_recipe(stage['id'],ingredient,slots)
        consumed={k:integer(q*n) for k,q in req.items()}
        debits={}
        for k,q in consumed.items():
            if k in self.data['manual']:
                debit=min(self.data['manual'][k],q); self.data['manual'][k]-=debit; debits[k]=debit
        log={'id':uuid.uuid4().hex,'stage':stage['id'],'count':n,'ingredient':ingredient,'slots':slots,'consumed':consumed,'manualDebits':debits,'source':source,'time':int(time.time()*1000)}
        if stage['id'] in self.substitutions():
            log.update(optimized=True,ingredientName=stage['ingredients'][0]['name'])
        self.data['ledger'].append(log)
        # A manual completion is not also automatically inferred from the same snapshot.
        if source=='Manual': self.prev=None
        return log
    def report(self):
        with self.lock:
            logs=collections.defaultdict(list); craft_counts=collections.Counter()
            for log in self.data['ledger']:
                craft_counts[log['stage']]+=log['count'];logs[log['stage']].append(log)
            reductions=collections.Counter(); stage_data=[]
            closed=set(self.data['closed']); overrides=self.substitutions();cap=self.optimizer_cap()
            cart={e['key']:dict(e) for e in self.data['cart']}
            for stage in PLAN:
                replacement=overrides.get(stage['id'])
                visible,totals,names=project(stage,logs[stage['id']],stage['id'] in closed,replacement)
                if replacement:
                    for item in stage['materials']+stage['ingredients']:
                        cart[item['key']]['base']-=item['total']
                    for k,n in totals.items():
                        if k not in cart:
                            typ,tier,id=k.split(':',2)
                            cart[k]={'key':k,'id':id,'name':names.get(k,id),'type':typ,'tier':int(tier),'base':0}
                        cart[k]['base']+=n
                if not cap or stage['end']<=cap:
                    for k,n in totals.items():reductions[k]+=n-visible['remaining'].get(k,0)
                stage_data.append(visible)
            rows=[]; livecounts=self.data['lastCounts']; manual=self.data['manual']
            for e in sorted(cart.values(),key=lambda x:(x['name'].casefold(),x['type'],x['tier'])):
                k=e['key']; reduction=min(e['base'],reductions[k]); rem=e['base']-reduction
                lc=livecounts.get(k)
                have=manual.get(k,lc['total'] if lc else 0)
                rows.append({**e,'remaining':rem,'removed':reduction,'have':have,'needed':max(0,rem-have),'complete':have>=rem,'manual':k in manual,'live':lc})
            base=sum(x['base'] for x in rows); remaining=sum(x['remaining'] for x in rows); needed=sum(x['needed'] for x in rows)
            return {'revision':self.revision,'rows':rows,'summary':{'entries':len(rows),'completed':sum(x['complete'] for x in rows),'base':base,'remaining':remaining,'needed':needed,'have':remaining-needed,'loggedCrafts':sum(craft_counts.values())},'stages':stage_data,'ledger':list(reversed(self.data['ledger'])),'pending':self.data['pending'],'detection':self.data['detection'],'mode':self.data['mode'],'cartName':self.data['cartName'],'instance':self.data['instance'],'connection':self.live,'lastLiveAt':self.data['lastLiveAt'],'cartPath':self.data['lastCartPath']}
    def action(self,p):
        with self.lock:
            if not isinstance(p,dict):raise ValueError('Expected action object.')
            action=p.get('action')
            if action=='count':
                k=str(p.get('key'))
                if k not in {e['key'] for e in self.report()['rows']}: raise ValueError('Unknown item.')
                self.data['manual'][k]=integer(p.get('value'))
            elif action=='use_live': self.data['manual'].pop(str(p.get('key')),None)
            elif action=='import':
                rows=parse_cart(p.get('cart')); self.use_cart(rows,str(p.get('name','Imported list'))[:180]); self.data['mode']='import'
            elif action=='preset':
                preset=p.get('preset')
                if preset not in ('full','early'):raise ValueError('Unknown preset.')
                self.use_cart(parse_cart(FULL if preset=='full' else EARLY),'All professions · 1–117' if preset=='full' else 'All professions · 1–103')
                self.data['mode']='import'
            elif action=='mode':
                if p.get('mode') not in ('import','follow'):raise ValueError('Invalid mode.')
                self.data['mode']=p['mode']; self.data['detection']={'mode':'off','stage':'','ingredient':'','slots':6};self.data['pending']=[]; self.last_sample=None; self.last_file_cart=None; self.prev=None
            elif action=='connect': self.connect(str(p.get('path','')))
            elif action=='log': self.record(p)
            elif action=='close_stage':
                k=p.get('stage')
                if k not in STAGES:raise ValueError('Unknown stage.')
                if p.get('closed'):
                    if k not in self.data['closed']:self.data['closed'].append(k)
                elif k in self.data['closed']:self.data['closed'].remove(k)
                self.prev=None
            elif action=='undo':
                log=next((x for x in self.data['ledger'] if x['id']==p.get('id')),None)
                if not log:raise ValueError('Log no longer exists.')
                for k,n in log.get('manualDebits',{}).items():
                    if k in self.data['manual']:self.data['manual'][k]=min(MAX,self.data['manual'][k]+n)
                self.data['ledger'].remove(log); self.prev=None
            elif action=='detection':
                mode=p.get('mode'); stage=p.get('stage',''); slots=integer(p.get('slots',6),0,6); ingredient=str(p.get('ingredient',''))
                if mode not in ('off','suggest','auto'):raise ValueError('Invalid detection mode.')
                if mode!='off':
                    if stage not in STAGES:raise ValueError('Select a stage.')
                    if slots and not ingredient:raise ValueError('Select an ingredient.')
                    self.validate_recipe(stage,ingredient,slots)
                self.data['detection']={'mode':mode,'stage':stage,'ingredient':ingredient,'slots':slots};self.prev=None
            elif action in ('confirm','dismiss'):
                pend=next((x for x in self.data['pending'] if x['id']==p.get('id')),None)
                if not pend:raise ValueError('Suggestion no longer exists.')
                if action=='confirm':self.record(pend,'Confirmed inventory match')
                self.data['pending'].remove(pend)
            elif action=='reset_ledger':
                for log in reversed(self.data['ledger']):
                    for k,n in log.get('manualDebits',{}).items():
                        if k in self.data['manual']:self.data['manual'][k]=min(MAX,self.data['manual'][k]+n)
                self.data['ledger']=[];self.data['closed']=[];self.data['pending']=[];self.prev=None
            else:raise ValueError('Unknown action.')
            self.save();return self.report()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args):
        if not self.path.startswith('/api/state'): super().log_message(fmt,*args)
    def allowed(self):
        port=self.server.server_address[1]
        host=self.headers.get('Host','')
        origin=self.headers.get('Origin')
        return host in (f'127.0.0.1:{port}',f'localhost:{port}') and (not origin or origin in (f'http://127.0.0.1:{port}', f'http://localhost:{port}'))
    def send_bytes(self,body,content_type,code=200):
        self.send_response(code); self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers();self.wfile.write(body)
    def send_json(self,obj,code=200):self.send_bytes(json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8',code)
    def do_GET(self):
        if not self.allowed():return self.send_json({'error':'Local access only'},403)
        route=urlsplit(self.path).path
        if route=='/api/state':return self.send_json(self.server.dashboard.report())
        if route=='/api/discover':return self.send_json({'paths':discover()})
        if route=='/api/export':
            state=self.server.dashboard.report()
            result={'schemaVersion':1,'entries':[{'id':x['id'],'displayName':x['name'],'type':x['type'],'materialTier':x['tier'],'source':'Manual','requiredAmount':x['remaining']} for x in state['rows'] if x['remaining']>0]}
            return self.send_json(result)
        if route in ('/','/index.html','/style.css','/app.js'):
            fname='index.html' if route=='/' else route.lstrip('/')
            types={'index.html':'text/html; charset=utf-8','style.css':'text/css; charset=utf-8','app.js':'text/javascript; charset=utf-8'}
            return self.send_bytes((ROOT/'web'/fname).read_bytes(),types[fname])
        return self.send_json({'error':'Not found'},404)
    def do_POST(self):
        if not self.allowed():return self.send_json({'error':'Local access only'},403)
        if urlsplit(self.path).path!='/api/action':return self.send_json({'error':'Not found'},404)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.send_json({'error':'JSON required'},415)
        try:
            n=integer(self.headers.get('Content-Length','0'),1,8_000_000)
            data=json.loads(self.rfile.read(n));self.send_json(self.server.dashboard.action(data))
        except (ValueError,TypeError,KeyError) as e:self.send_json({'error':str(e)},400)
        except OSError as e:self.send_json({'error':f'Local file error: {e}'},500)

def main():
    parser=argparse.ArgumentParser(description='Wynn Companion (local only)')
    parser.add_argument('--port',type=int,default=8765);parser.add_argument('--instance',default='');parser.add_argument('--state',default=str(pathlib.Path.home()/'.local/share/wynn-companion/state.json'));parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args(); dash=Dashboard(args.state)
    if args.instance: dash.connect(args.instance);dash.data['mode']='follow';dash.save()
    elif not dash.data['instance']:
        found=discover()
        if len(found)==1:dash.connect(found[0]);dash.save()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler);server.dashboard=dash
    def watcher():
        while True:
            try:dash.refresh()
            except Exception as e:print('Refresh error:',e)
            time.sleep(1)
    threading.Thread(target=watcher,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_address[1]}'
    print(f'Wynn Companion is running at {url}\nPress Ctrl+C to stop.',flush=True)
    if not args.no_browser:
        threading.Timer(.45,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
