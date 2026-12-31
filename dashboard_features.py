"""0.3.2: outstanding content, scheduled world events, and server-only API auth."""
import json
import pathlib
import threading
import time
import uuid
from urllib.parse import urlsplit

import content_sources as cs
import event_alerts as ea
import ingredient_substitutions as substitutions
from ingredient_catalog import Catalog
from material_catalog import MaterialCatalog
from account_overview import AccountOverview
import profession_sync as ps
import server as app
from wynn_api import WynnApi, config_dir, safe_write

ROOT=pathlib.Path(__file__).resolve().parent
INJECT=b'<link rel="stylesheet" href="/world-events.css"><script src="/world-events.js" defer></script><link rel="stylesheet" href="/ingredient-finder.css"><script src="/ingredient-finder.js" defer></script><script src="/material-finder.js" defer></script><link rel="stylesheet" href="/ingredient-optimizer.css"><script src="/ingredient-optimizer.js" defer></script><link rel="stylesheet" href="/account-overview.css"><script src="/account-overview.js" defer></script>'
def extend(BaseDashboard,BaseHandler):
    class ExpandedDashboard(BaseDashboard):
        def __init__(self,path):
            super().__init__(path)
            self.api=WynnApi()
            self._auth_lock=threading.Lock()
            self._sync_fetch=lambda player:ps.fetch_profile(player,self.api)
            self._quest_fetch=lambda:self._fetch_quest_count()
            self.catalog_path=config_dir()/'quest-catalog-cache.json'
            self.quest_catalog=cs.Source(cs.fetch_quests,86400,self._content_changed,cs.read_quest_cache(self.catalog_path),lambda rows:safe_write(self.catalog_path,rows))
            self.raid_catalog=cs.Source(lambda:cs.named_list(self.api.get('map/raids')),3600,self._content_changed)
            self.trial_catalog=cs.Source(lambda:cs.named_list(self.api.get('map/time-trials')),3600,self._content_changed)
            interval=self.data.get('worldEventIntervalSeconds',120)
            if type(interval) is not int or not 120<=interval<=3600:interval=120
            self.events=cs.Source(lambda:cs.normalize_events(self.api.get('map/world-events')),interval)
            self.event_alerts=ea.EventAlerts(self)
            self.ingredients=Catalog(self.api)
            self.materials=MaterialCatalog(self.api,self.ingredients)
            self.overview=AccountOverview(self)
        def refresh(self):
            super().refresh()
            self.event_alerts.step()
        def _content_changed(self):
            with self.lock:self._completion_version+=1
        def _fetch_quest_count(self):
            total=self.api.get('map/quests',limit=16000).get('quests')
            if type(total) is not int or not 1<=total<=100000:
                raise ValueError('Quest count unavailable.')
            return total
        def report(self):
            r=super().report()
            r['wynnApi']=self.api.report()
            r['worldEventAlerts']=self.event_alerts.status()
            with self.lock:r['ingredientPlan']=substitutions.status(self)
            return r
        def completion_report(self):
            r=super().completion_report()
            if r['available']:
                self.quest_catalog.ensure();self.raid_catalog.ensure();self.trial_catalog.ensure()
            r['catalogs']={'quests':self.quest_catalog.snapshot(),
                           'dungeons':{'data':[{'name':n,'level':None} for n in cs.DUNGEONS],
                                       'source':'Documented dungeon names · reference list'},
                           'raids':self.raid_catalog.snapshot(),'timeTrials':self.trial_catalog.snapshot()}
            return r
        def import_catalog(self,html):
            if not isinstance(html,str) or len(html)>8_000_000:raise ValueError('Select a saved Quest wiki HTML file under 8 MB.')
            rows=cs.parse_quests(html)
            self.quest_catalog.replace(rows)
            return {'count':len(rows),'message':'Quest catalog imported. Outstanding quests updated.'}
        def events_report(self):
            self.events.ensure()
            snap=self.events.snapshot()
            return {**snap,'intervalSeconds':self.events.ttl,'now':int(time.time()*1000),'alerts':self.event_alerts.status(),'alertDue':bool(self.event_alerts.due())}
        def event_interval(self,value):
            interval=app.integer(value,120,3600)
            with self.events.lock:
                self.events.ttl=interval
                self.events.due=time.monotonic()+max(0,interval-(time.time()-self.events.checked/1000)) if self.events.checked else 0
            with self.lock:
                self.data['worldEventIntervalSeconds']=interval
                self.save()
            return self.events_report()
        def auth_action(self,p):
            kind=p.get('action')
            with self._auth_lock:
                if kind=='test':
                    self.api.test(p.get('token') or None)
                    return {'message':'Wynncraft confirmed authenticated access. Save the token to use it.',**self.api.report()}
                if kind=='save':self.api.save(p.get('token'))
                elif kind=='remove':self.api.remove()
                else:raise ValueError('Unknown authentication action.')
                # Invalidate in-flight profile reads from previous credential context.
                with self.lock:
                    self._sync_generation+=1
                    s=self._sync()
                    s['profile']={};s['lastChecked']=0;s['lastSuccess']=0;s['error']='';s['errorUntil']=0
                    self._completion_chars={};self._completion_checked=0;self._completion_version+=1
                    self._next_attempt=0
                    self.save()
                self._schedule(force=True)
                return {'message':'Authenticated token saved.' if kind=='save' else 'Token removed; guest mode enabled.',**self.api.report()}

    class ExpandedHandler(BaseHandler):
        def send_bytes(self,body,content_type,code=200):
            if code==200 and content_type.startswith('text/html') and urlsplit(self.path).path in ('/','/index.html'):
                body=body.replace(b'</head>',INJECT+b'</head>',1)
            return super().send_bytes(body,content_type,code)
        def do_GET(self):
            route=urlsplit(self.path).path
            if route not in ('/api/world-events','/api/wynn-auth','/world-events.js','/world-events.css','/api/ingredients','/api/materials','/material-finder.js','/ingredient-optimizer.js','/ingredient-optimizer.css','/ingredient-finder.js','/ingredient-finder.css','/api/account-overview','/account-overview.js','/account-overview.css'):
                return super().do_GET()
            if not self.allowed():return self.send_json({'error':'Local access only'},403)
            if route=='/api/world-events':return self.send_json(self.server.dashboard.events_report())
            if route=='/api/wynn-auth':return self.send_json(self.server.dashboard.api.report())
            if route=='/api/account-overview':return self.send_json(self.server.dashboard.overview.report())
            if route=='/api/ingredients':return self.send_json(self.server.dashboard.ingredients.report())
            if route=='/api/materials':return self.send_json(self.server.dashboard.materials.report())
            try:return self.send_bytes((ROOT/'web'/route[1:]).read_bytes(),'text/javascript; charset=utf-8' if route.endswith('.js') else 'text/css; charset=utf-8')
            except OSError:return self.send_json({'error':'Asset unavailable'},404)
        def do_POST(self):
            route=urlsplit(self.path).path
            routes=('/api/wynn-auth','/api/world-events/settings','/api/world-events/beacon','/api/world-events/alerts','/api/completion/import-catalog','/api/account-overview/capture','/api/ingredient-plan')
            if route not in routes:return super().do_POST()
            if not self.allowed():return self.send_json({'error':'Local access only'},403)
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.send_json({'error':'JSON required'},415)
            try:
                n=app.integer(self.headers.get('Content-Length','0'),1,10_000_000 if route.endswith('import-catalog') else 10000)
                p=json.loads(self.rfile.read(n))
                if not isinstance(p,dict):raise ValueError('Expected JSON object.')
                d=self.server.dashboard
                if route=='/api/ingredient-plan':return self.send_json(substitutions.action(d,p))
                if route=='/api/account-overview/capture':return self.send_json(d.overview.capture(p))
                if route=='/api/wynn-auth':return self.send_json(d.auth_action(p))
                if route=='/api/world-events/settings':return self.send_json(d.event_interval(p.get('intervalSeconds')))
                if route=='/api/world-events/alerts':return self.send_json(d.event_alerts.action(p))
                if route=='/api/completion/import-catalog':return self.send_json(d.import_catalog(p.get('html')))
                # Only server-known event coordinates; never arbitrary commands.
                data=d.events.snapshot()['data'] or []
                event=next((e for e in data if e['id']==p.get('event')),None)
                if not event:raise ValueError('Unknown world event.')
                i=app.integer(p.get('location'),0,max(0,len(event['locations'])-1))
                if not event['locations']:raise ValueError('No known event coordinates.')
                target=event['locations'][i]['event']
                nav=self.nav()
                with nav.lock:
                    root=nav.bridge_dir();status=nav.status()
                    if not root or status.get('status')!='ready':raise ValueError('The Minecraft navigation bridge is not ready.')
                    rid=str(uuid.uuid4())
                    app.atomic_json(root/'navigation_request.json',{'schemaVersion':1,'id':rid,'timestamp':int(time.time()*1000),**target,'label':event['name'][:80]})
                return self.send_json({'requestId':rid,'status':'queued',**target})
            except (ValueError,TypeError,KeyError,IndexError) as e:
                # Tokens are never placed in URLs/response bodies/logs.
                return self.send_json({'error':str(e) if route!='/api/wynn-auth' or type(e) is ValueError else 'Authentication request failed.'},400)
            except OSError:return self.send_json({'error':'Could not save local configuration or reach source.'},500)
        def log_message(self,fmt,*args):
            if self.path.startswith(('/api/wynn-auth','/api/world-events','/api/ingredients','/api/materials','/api/account-overview')):return
            return super().log_message(fmt,*args)
    return ExpandedDashboard,ExpandedHandler
