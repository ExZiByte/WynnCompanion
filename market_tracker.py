"""Read-only Wynnventory v2 integration and local gathering contracts.

Sale listings are never interpreted as buy offers. Contracts are user-entered
observations or direct agreements; no trade or gameplay is automated.
"""
import collections
import copy
import json
import math
import pathlib
import stat
import threading
import time
import uuid
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

import server as app
import navigation_sync as nav
from wynn_api import NoRedirect, config_dir, safe_write, token_value

ROOT = pathlib.Path(__file__).resolve().parent
BASE = 'https://wynnventory.com/api/v2/'
DEFAULT_INTERVAL = 120
MAX_CONTRACTS = 1000
MAX_PRICE = 1_000_000
MAX_QUANTITY = 1_000_000
MAX_LOGS = 3000

def number(value, lo, hi):
    return app.integer(value,lo,hi)

def label(value, maximum=120, required=True):
    if not isinstance(value,str):
        raise ValueError('Enter text.')
    value=value.strip()
    if len(value)>maximum or any(ord(c)<32 for c in value) or required and not value:
        raise ValueError('Enter valid text (maximum '+str(maximum)+' characters).')
    return value

def listing_rows(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('data'),list) or not isinstance(payload.get('pagination'),dict):
        raise ValueError('Unexpected Wynnventory listing response.')
    rows=[]
    for row in payload['data'][:50]:
        if not isinstance(row,dict):continue
        try:
            name=label(row.get('name'),240)
            amount=number(row.get('amount'),1,app.MAX)
            price=number(row.get('listing_price'),0,app.MAX)
        except ValueError:continue
        tier=row.get('tier')
        rows.append({'name':name,'amount':amount,'listingPrice':price,
                     'tier':tier if type(tier) is int and 1<=tier<=3 else None,
                     'type':str(row.get('item_type') or '')[:80],
                     'timestamp':str(row.get('timestamp') or '')[:64]})
    p=payload['pagination']
    return {'rows':rows, 'page':number(p.get('page'),1,1_000_000),
            'totalPages':number(p.get('total_pages'),0,1_000_000),
            'totalItems':number(p.get('total_items'),0,app.MAX)}

class MarketAPI:
    def __init__(self,path=None):
        self.path=pathlib.Path(path) if path else config_dir()/'wynnventory-key.json'
        self.lock=threading.RLock()
        self._key='';self._verified=False;self._warning=''
        self._cache=collections.OrderedDict()
        self._blocked=0;self._next=0
        try:
            if self.path.exists():
                if self.path.is_symlink() or not self.path.is_file() or self.path.stat().st_size>8192 or stat.S_IMODE(self.path.stat().st_mode)&0o077:
                    raise ValueError('Insecure key file.')
                self._key=token_value(json.loads(self.path.read_text()).get('key'))
        except (ValueError,OSError,TypeError,AttributeError):
            self._warning='Could not read Wynnventory key securely. Save it again in Settings.'
    def status(self):
        with self.lock:
            return {'configured':bool(self._key),'authenticated':self._verified,
                    'warning':self._warning,'cooldownSeconds':max(0,math.ceil(self._blocked-time.monotonic()))}
    def _get(self,route,key,params=None):
        if route not in ('status','market/listings'):raise ValueError('Invalid market endpoint.')
        url=BASE+route+('?' + urlencode(params) if params else '')
        request=Request(url,headers={'Accept':'application/json','X-API-Key':key,'User-Agent':'WynnCompanion/0.3.3'})
        try:
            with build_opener(NoRedirect()).open(request,timeout=10) as response:
                body=response.read(2_000_001)
                if len(body)>2_000_000:raise ValueError('Wynnventory response too large.')
                return json.loads(body)
        except HTTPError as exc:
            if exc.code==429:
                try:retry=max(60,min(3600,int(exc.headers.get('Retry-After','60'))))
                except (TypeError,ValueError):retry=60
                self._blocked=time.monotonic()+retry
                raise ValueError('Wynnventory rate limit reached. Wait '+str(retry)+' seconds.') from None
            raise ValueError('Wynnventory returned HTTP '+str(exc.code)+'. Check access and API key.') from None
        except (OSError,TimeoutError):raise ValueError('Could not reach Wynnventory.') from None
        except (UnicodeError,json.JSONDecodeError):raise ValueError('Invalid Wynnventory response.') from None
    def _test_locked(self,key):
        if time.monotonic()<self._blocked:raise ValueError('Wynnventory is in rate-limit cooldown.')
        if time.monotonic()<self._next:raise ValueError('Wait a few seconds before testing again.')
        self._next=time.monotonic()+2
        data=self._get('status',key)
        if not isinstance(data,dict) or data.get('data')!={'status':'ok','version':'v2'}:
            # Allow additional status fields, but require documented markers.
            status=data.get('data') if isinstance(data,dict) else None
            if not isinstance(status,dict) or status.get('status')!='ok' or status.get('version')!='v2':
                raise ValueError('Wynnventory did not confirm API access.')
    def auth(self,p):
        with self.lock:
            action=p.get('action')
            if action=='remove':
                self.path.unlink(missing_ok=True)
                self._key='';self._verified=False;self._warning='';self._cache.clear()
                message='Wynnventory key removed.'
            elif action in ('save','test'):
                candidate=p.get('key') or (self._key if action=='test' else '')
                key=token_value(candidate)
                self._test_locked(key)
                if action=='save':
                    safe_write(self.path,{'key':key})
                    self._key=key;self._verified=True;self._warning='';self._cache.clear()
                elif key==self._key:self._verified=True
                message='Wynnventory API key validated'+(' and saved.' if action=='save' else '.')
            else:raise ValueError('Unknown authentication action.')
            return {**self.status(),'message':message}
    def listings(self,name,tier,page,sort,interval):
        name=label(name,160,False)
        tier=number(tier,0,3);page=number(page,1,10000)
        if sort not in ('timestamp_desc','listing_price_asc','listing_price_desc'):raise ValueError('Unknown market sort.')
        cache_key=(name.casefold(),tier,page,sort)
        with self.lock:
            if not self._key:raise ValueError('Add your Wynnventory API key in Settings first.')
            now=time.monotonic()
            cached=self._cache.get(cache_key)
            if cached and now-cached[0]<interval:
                return {**cached[1],'cached':True,'stale':False}
            try:
                if now<self._blocked:raise ValueError('Wynnventory is in rate-limit cooldown.')
                if now<self._next:raise ValueError('Wait a few seconds before the next market request.')
                self._next=now+2
                params={'page':page,'page_size':50,'sort':sort}
                if name:params['item_name']=name
                if tier:params['tier']=tier
                data=listing_rows(self._get('market/listings',self._key,params))
                data.update(checked=int(time.time()*1000),cached=False,stale=False,source='Wynnventory sell listings')
                self._verified=True;self._warning=''
                self._cache[cache_key]=(time.monotonic(),data)
                self._cache.move_to_end(cache_key)
                while len(self._cache)>64:self._cache.popitem(last=False)
                return data
            except ValueError as exc:
                if 'HTTP 401' in str(exc) or 'HTTP 403' in str(exc):
                    self._verified=False;self._warning='Wynnventory rejected the key or its scope.'
                    self._cache.clear()
                    raise
                if cached:return {**cached[1],'cached':True,'stale':True,'warning':str(exc)}
                raise

def contract_item(name,kind,tier):
    kind=label(kind,20).upper()
    if kind not in ('MATERIAL','INGREDIENT'):raise ValueError('Choose a material or ingredient.')
    tier=number(tier,1,3) if kind=='MATERIAL' else 0
    name=label(name,160)
    # Prefer exact known catalog display name and ID, including all material tiers.
    exact=next(((k,n) for k,n in nav.ITEMS.items() if k.startswith(kind+':') and app.normal(n)==app.normal(name)),None)
    if exact:
        base_key,name=exact
        key=f'{kind}:{tier}:{base_key.split(":",2)[2]}'
        nav_key=base_key
    else:
        key=app.key({'type':kind,'materialTier':tier,'displayName':name})
        nav_key=None
    return {'name':name,'type':kind,'tier':tier,'key':key,'navKey':nav_key}

def now_ms():return int(time.time()*1000)

def contract_row(raw,stamp):
    item=contract_item(raw.get('name'),raw.get('type'),raw.get('tier'))
    source=raw.get('source')
    if source not in ('direct','observed'):raise ValueError('Choose contract source.')
    minutes=number(raw.get('validMinutes',0),0,10080)
    if source=='observed' and minutes==0:raise ValueError('Observed orders require an expiry; verify them in-game.')
    return {**item,'id':uuid.uuid4().hex,'buyer':label(raw.get('buyer',''),80,source=='direct'),
            'source':source,'quantity':number(raw.get('quantity'),1,MAX_QUANTITY),
            'unitPrice':number(raw.get('unitPrice'),1,MAX_PRICE),'rate':number(raw.get('rate',0),0,100000),
            'createdAt':stamp,'verifiedAt':stamp,'expiresAt':stamp+minutes*60000 if minutes else None,
            'gathered':0,'delivered':0,'cancelled':False,'paid':0,'minutesSpent':0}

class Board:
    def __init__(self,dashboard):
        self.d=dashboard
    def report(self):
        with self.d.lock:
            data=self.d.data
            rows=[];now=now_ms()
            for c in data.get('marketContracts',[]):
                item=copy.deepcopy(c)
                remaining=c['quantity']-c['delivered']
                expired=bool(c['expiresAt'] and c['expiresAt']<=now)
                active=not c['cancelled'] and remaining>0 and not expired
                stock=data.get('lastCounts',{}).get(c['key'])
                available=stock.get('total') if stock else None
                gathered=min(c['gathered'],remaining)
                needed=max(0,remaining-gathered)
                rate=c['rate']
                minutes=needed/rate if rate else None
                item.update(remaining=remaining,active=active,expired=expired,needed=needed,
                            stock=available,stockLive=self.d.live.get('status')=='live',
                            stockChecked=data.get('lastLiveAt',0),payout=remaining*c['unitPrice'],
                            estimatedMinutes=minutes,estimatedHourly=rate*60*c['unitPrice'] if rate else None)
                rows.append(item)
            active=[x for x in rows if x['active']]
            by_type={}
            for x in rows:
                typ=x['name'].rsplit(' ',1)[-1].lower() if x['type']=='MATERIAL' else 'ingredient'
                profession={'ingot':'Mining','gem':'Mining','wood':'Woodcutting','paper':'Woodcutting','meat':'Fishing','oil':'Fishing','string':'Farming','grains':'Farming'}.get(typ,'Ingredients / other')
                x['profession']=profession
                g=by_type.setdefault(profession,{'paid':0,'minutes':0,'timedPaid':0})
                g['paid']+=x['paid'];g['minutes']+=x['minutesSpent'];g['timedPaid']+=x.get('timedPaid',0)
            for g in by_type.values():g['hourly']=round(g['timedPaid']*60/g['minutes']) if g['minutes'] else None
            return {'contracts':rows,'history':copy.deepcopy(data.get('marketHistory',[])[-100:][::-1]),
                    'summary':{'active':len(active),'openQuantity':sum(x['remaining'] for x in active),
                    'potentialPayout':sum(x['payout'] for x in active),'earnings':sum(x['paid'] for x in rows),'professions':by_type},
                    'intervalSeconds':data.get('marketIntervalSeconds',DEFAULT_INTERVAL),'now':now,
                    'catalog':sorted([{'name':n,'type':k.split(':')[0]} for k,n in nav.ITEMS.items()],key=lambda x:x['name'].casefold())}
    def action(self,p):
        with self.d.lock:
            data=self.d.data;kind=p.get('action');stamp=now_ms()
            rows=data.setdefault('marketContracts',[]);history=data.setdefault('marketHistory',[])
            if kind=='interval':
                data['marketIntervalSeconds']=number(p.get('seconds'),30,3600)
            elif kind=='add':
                if len(rows)>=MAX_CONTRACTS:raise ValueError('Contract limit reached.')
                rows.append(contract_row(p,stamp))
            else:
                c=next((x for x in rows if x['id']==p.get('id')),None)
                if c is None:raise ValueError('Unknown contract.')
                remaining=c['quantity']-c['delivered']
                if kind=='cancel':
                    if not remaining:raise ValueError('Completed contract cannot be cancelled.')
                    c['cancelled']=True
                elif kind=='delete':
                    if c['delivered'] or c['paid']:raise ValueError('Keep fulfilled contracts for earnings history.')
                    rows.remove(c)
                elif kind=='verify':
                    if c['cancelled'] or not remaining:raise ValueError('Contract is closed.')
                    minutes=number(p.get('validMinutes'),1,10080)
                    c['verifiedAt']=stamp;c['expiresAt']=stamp+minutes*60000
                elif kind=='progress':
                    if c['cancelled'] or not remaining:raise ValueError('Contract is closed.')
                    c['gathered']=number(p.get('gathered'),0,remaining)
                    c['rate']=number(p.get('rate'),0,100000)
                elif kind=='deliver':
                    if c['cancelled'] or not remaining:raise ValueError('Contract is closed.')
                    if c['expiresAt'] and c['expiresAt']<=stamp:raise ValueError('Reconfirm expired order before recording delivery.')
                    qty=number(p.get('quantity'),1,remaining)
                    paid=number(p.get('paid'),0,MAX_PRICE*MAX_QUANTITY)
                    minutes=number(p.get('minutes',0),0,10080)
                    if len(history)>=MAX_LOGS:raise ValueError('Delivery history limit reached.')
                    c['gathered']=max(0,c['gathered']-qty)
                    c['delivered']+=qty;c['paid']+=paid;c['minutesSpent']+=minutes
                    if minutes:c['timedPaid']=c.get('timedPaid',0)+paid
                    history.append({'id':uuid.uuid4().hex,'contractId':c['id'],'name':c['name'],'quantity':qty,'paid':paid,'minutes':minutes,'at':stamp})
                else:raise ValueError('Unknown contract action.')
            self.d.save()
            return self.report()

INJECT=b'<link rel="stylesheet" href="/market-tracker.css"><script src="/market-tracker.js" defer></script>'
def extend(BaseDashboard,BaseHandler):
    class MarketDashboard(BaseDashboard):
        def __init__(self,path):
            super().__init__(path)
            self.market_api=MarketAPI()
            self.market_board=Board(self)
    class MarketHandler(BaseHandler):
        def send_bytes(self,body,content_type,code=200):
            if code==200 and content_type.startswith('text/html') and urlsplit(self.path).path in ('/','/index.html'):
                body=body.replace(b'</head>',INJECT+b'</head>',1)
            return super().send_bytes(body,content_type,code)
        def do_GET(self):
            from urllib.parse import parse_qs
            u=urlsplit(self.path)
            if u.path not in ('/api/market/board','/api/market/auth','/api/market/listings','/market-tracker.js','/market-tracker.css'):
                return super().do_GET()
            if not self.allowed():return self.send_json({'error':'Local access only'},403)
            d=self.server.dashboard
            try:
                if u.path=='/api/market/auth':return self.send_json(d.market_api.status())
                if u.path=='/api/market/board':return self.send_json(d.market_board.report())
                if u.path=='/api/market/listings':
                    q=parse_qs(u.query);v=lambda k,default:q.get(k,[default])[0]
                    with d.lock:interval=d.data.get('marketIntervalSeconds',DEFAULT_INTERVAL)
                    return self.send_json(d.market_api.listings(v('name',''),v('tier',0),v('page',1),v('sort','timestamp_desc'),interval))
                return self.send_bytes((ROOT/'web'/u.path[1:]).read_bytes(),'text/javascript; charset=utf-8' if u.path.endswith('.js') else 'text/css; charset=utf-8')
            except ValueError as e:return self.send_json({'error':str(e)},400)
            except OSError:return self.send_json({'error':'Market request could not be completed.'},500)
        def do_POST(self):
            route=urlsplit(self.path).path
            if route not in ('/api/market/auth','/api/market/board'):return super().do_POST()
            if not self.allowed():return self.send_json({'error':'Local access only'},403)
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.send_json({'error':'JSON required'},415)
            try:
                n=number(self.headers.get('Content-Length',0),1,12000)
                p=json.loads(self.rfile.read(n))
                if not isinstance(p,dict):raise ValueError('Expected object.')
                d=self.server.dashboard
                return self.send_json(d.market_api.auth(p) if route.endswith('/auth') else d.market_board.action(p))
            except (ValueError,TypeError,KeyError) as e:
                return self.send_json({'error':str(e) if isinstance(e,ValueError) else 'Invalid market request.'},400)
            except OSError:return self.send_json({'error':'Could not save local market configuration.'},500)
        def log_message(self,fmt,*args):
            if self.path.startswith('/api/market/'):return
            return super().log_message(fmt,*args)
    return MarketDashboard,MarketHandler
