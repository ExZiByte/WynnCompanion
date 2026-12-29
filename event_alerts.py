"""Favorite-only scheduled World Event notifications, local delivery, persistent deduplication."""
import html
import math
import shutil
import subprocess
import threading
import time

import server as app

LEADS=(0,1,2,3,5,10,15)
MODES=('off','desktop','browser')
GRACE_MS=45_000
SEEN_TTL_MS=2*86400_000

def desktop_notify(title,body):
    command=shutil.which('notify-send')
    if not command:
        raise ValueError('notify-send is not installed. Use Browser mode or install your distribution’s libnotify package.')
    try:
        result=subprocess.run([command,'--app-name=Wynn Companion','--urgency=normal','--',html.escape(title),html.escape(body)],
                              timeout=5,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
    except (OSError,subprocess.TimeoutExpired):
        raise ValueError('Could not contact the desktop notification service.') from None
    if result.returncode:
        raise ValueError('Desktop notification service unavailable. Try Browser mode.')
    return True

def event_alerts(events,settings,seen,now,ttl):
    """Only fresh, known, favorited schedules. One alert per ID + occurrence."""
    if settings['mode']=='off' or not settings['favorites'] or not events.get('checked') or events.get('error'):
        return []
    age=now-events['checked']
    if age< -5000 or age>min(300_000,(ttl+30)*1000):return []
    out=[]
    for event in events.get('data') or []:
        ident=event.get('id');when=event.get('schedule')
        if ident not in settings['favorites'] or type(when) is not int:continue
        delta=when-now
        if delta>settings['leadMinutes']*60_000 or delta< -GRACE_MS:continue
        occurrence=ident+'@'+str(when)
        if occurrence in seen:continue
        loc=event.get('locations') or []
        location=loc[0].get('event') if loc else None
        body=('Scheduled in '+str(max(1,math.ceil(delta/60_000)))+' min.' if delta>0 else 'Scheduled start is now (not confirmed active).')
        if location:body+=' Coordinates: '+', '.join(str(location[k]) for k in ('x','y','z'))+'.'
        out.append({'id':occurrence,'event':ident,'schedule':when,'title':event['name']+' — World Event','body':body})
    return sorted(out,key=lambda x:x['schedule'])

class EventAlerts:
    def __init__(self,dashboard):
        self.d=dashboard
        self.sending=False
        self.error=''
        self.last_delivery=0
        self.retry=0
    def settings(self):
        raw=self.d.data.get('worldEventAlerts',{})
        if not isinstance(raw,dict):raw={}
        favorites=raw.get('favorites',{})
        if not isinstance(favorites,dict):favorites={}
        favorites={k:v for k,v in list(favorites.items())[:500] if isinstance(k,str) and isinstance(v,str)}
        mode=raw.get('mode','off');lead=raw.get('leadMinutes',5)
        return {'mode':mode if mode in MODES else 'off','leadMinutes':lead if type(lead) is int and lead in LEADS else 5,'favorites':favorites,'updatedAt':raw.get('updatedAt',0) if type(raw.get('updatedAt',0)) is int else 0}
    def status(self):
        with self.d.lock:
            return {**self.settings(),'desktopAvailable':bool(shutil.which('notify-send')),
                    'error':self.error,'lastDelivery':self.last_delivery}
    def due_locked(self,now):
        settings=self.settings()
        seen=self.d.data.get('worldEventAlertSeen',{})
        if not isinstance(seen,dict):seen={}
        due=event_alerts(self.d.events.snapshot(),settings,seen,now,self.d.events.ttl)
        return due
    def due(self):
        with self.d.lock:return self.due_locked(int(time.time()*1000))
    def seen_locked(self,alerts,now):
        old=self.d.data.get('worldEventAlertSeen',{})
        if not isinstance(old,dict):old={}
        seen={k:v for k,v in old.items() if type(v) is int and now-SEEN_TTL_MS<=v<=now+60_000}
        seen.update({x['id']:now for x in alerts})
        self.d.data['worldEventAlertSeen']=seen
        self.d.save()
    def action(self,p):
        action=p.get('action')
        if action=='test':
            # Explicit user-triggered test, not an automatic event alert.
            desktop_notify('Wynn Companion','Desktop notifications are working.')
            with self.d.lock:self.error=''
            return {**self.status(),'message':'Test notification sent.'}
        with self.d.lock:
            settings=self.settings()
            if action=='settings':
                mode=p.get('mode')
                lead=app.integer(p.get('leadMinutes'),0,15)
                if mode not in MODES or lead not in LEADS:raise ValueError('Choose a notification mode and lead time.')
                if mode=='desktop' and not shutil.which('notify-send'):raise ValueError('notify-send unavailable; choose Browser mode.')
                settings.update(mode=mode,leadMinutes=lead)
                self.error='';self.retry=0
            elif action=='favorite':
                ident=p.get('id');favorite=p.get('favorite')
                if not isinstance(ident,str) or not isinstance(favorite,bool):raise ValueError('Invalid favorite.')
                if favorite:
                    match=next((e for e in self.d.events.snapshot()['data'] or [] if e['id']==ident),None)
                    if not match:raise ValueError('Unknown event; refresh the schedule first.')
                    if len(settings['favorites'])>=500 and ident not in settings['favorites']:raise ValueError('Favorite limit reached.')
                    settings['favorites'][ident]=match['name']
                else:settings['favorites'].pop(ident,None)
            elif action=='claim':
                # Browser mode only. Claim once under the shared lock so multiple
                # open tabs cannot deliver the same occurrence twice.
                if settings['mode']!='browser':return {'alerts':[]}
                now=int(time.time()*1000)
                alerts=self.due_locked(now)
                if alerts:
                    self.seen_locked(alerts,now)
                    self.last_delivery=now
                return {'alerts':alerts}
            else:raise ValueError('Unknown notification action.')
            settings['updatedAt']=max(settings['updatedAt']+1,int(time.time()*1000))
            self.d.data['worldEventAlerts']=settings
            self.d.save()
        return self.status()
    def step(self):
        # Runs from the existing server watcher, independent of open browser tabs.
        with self.d.lock:
            settings=self.settings()
            if settings['mode']=='off' or not settings['favorites']:return
        self.d.events.ensure()
        with self.d.lock:
            if settings['mode']!='desktop' or self.sending or time.monotonic()<self.retry:return
            due=self.due_locked(int(time.time()*1000))
            if not due:return
            self.sending=True
        threading.Thread(target=self._send,args=(due,),name='Wynn event notification',daemon=True).start()
    def _send(self,alerts):
        try:
            for alert in alerts:
                with self.d.lock:
                    # Recheck favorites and occurrence after a settings/schedule change.
                    if self.settings()['mode']!='desktop' or alert['id'] not in {a['id'] for a in self.due_locked(int(time.time()*1000))}:continue
                desktop_notify(alert['title'],alert['body'])
                with self.d.lock:
                    now=int(time.time()*1000)
                    self.seen_locked([alert],now);self.last_delivery=now;self.error=''
        except (ValueError,OSError) as e:
            with self.d.lock:self.error=str(e);self.retry=time.monotonic()+30
        finally:
            with self.d.lock:self.sending=False
