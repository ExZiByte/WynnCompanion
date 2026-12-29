"""Public content catalogs and schedule metadata. No account data goes to Wiki."""
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import pathlib
import re
import threading
import time
import unicodedata
from urllib.request import Request, build_opener
from wynn_api import NoRedirect, safe_write, ApiCooldown

WIKI='https://wynncraft.wiki.gg/wiki/Quests'
# Named live dungeon reference from the documented DungeonList and wiki.
# Exclude old generic aliases and the removed normal Lost Sanctuary.
DUNGEONS=('Decrepit Sewers','Infested Pit','Timelost Sanctum','Underworld Crypt',
          'Sand-Swept Tomb','Ice Barrows','Undergrowth Ruins',"Galleon's Graveyard",
          'Fallen Factory','Eldritch Outlook','Corrupted Decrepit Sewers',
          'Corrupted Infested Pit','Corrupted Lost Sanctuary','Corrupted Underworld Crypt',
          'Corrupted Sand-Swept Tomb','Corrupted Ice Barrows','Corrupted Undergrowth Ruins',
          "Corrupted Galleon's Graveyard")
def key(name):
    return ' '.join(unicodedata.normalize('NFKC', name or '').replace('’',"'").replace('–','-').replace('—','-').casefold().split())

def quest_aliases(name, mini=False):
    k=key(name); out={k}
    # Documented API display names changed in v3.7.3. Match only explicit
    # mini-quest prefix and numbered storyline prefixes; no fuzzy matching.
    if mini or k.startswith(('mini-quest - ','miniquest - ')):
        bare=re.sub(r'^mini-?quest\s*-\s*','',k)
        out.update((bare,'mini-quest - '+bare))
    if re.match(r'^realm of light [ivx]+\s*-\s*',k):
        out.add(re.sub(r'^realm of light [ivx]+\s*-\s*','',k))
    return out

def int_or_none(n):
    return n if type(n) is int and 0<=n<=100000 else None

def text(s,maxlen=240):
    return s.strip()[:maxlen] if isinstance(s,str) else ''

class QuestTables(HTMLParser):
    """Extract title and first level column from current quest tables only."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth=0;self.row=None;self.cell=None;self.table=[];self.results=[];self.suppress=0
    def handle_starttag(self, tag, attrs):
        if tag=='table':
            self.depth+=1
            if self.depth==1:self.table=[]
        if self.depth!=1:return
        if tag=='tr':self.row=[]
        elif tag in ('td','th') and self.row is not None:self.cell=[]
        elif tag in ('sup','script','style') and self.cell is not None:self.suppress+=1
    def handle_data(self,data):
        if self.depth==1 and self.cell is not None and not self.suppress:self.cell.append(data)
    def handle_endtag(self,tag):
        if self.depth==1:
            if tag in ('sup','script','style') and self.suppress:self.suppress-=1
            if tag in ('td','th') and self.cell is not None and self.row is not None:
                self.row.append(' '.join(''.join(self.cell).split()));self.cell=None;self.suppress=0
            if tag=='tr' and self.row:
                self.table.append(self.row);self.row=None;self.cell=None
            if tag=='table':self.process(self.table);self.table=[];self.row=None;self.cell=None
        if tag=='table' and self.depth:self.depth-=1
    def process(self, table):
        if not table:return
        for i,row in enumerate(table[:5]):
            hdr=[key(x) for x in row]
            if any('removed' in x or 'replaced' in x for x in hdr):return
            if not hdr:continue
            title=hdr[0].replace('-','').replace(' ','')
            if title not in ('questname','miniquestname'):continue
            mini=title=='miniquestname'
            for cells in table[i+1:]:
                if len(cells)<2:continue
                name=text(cells[0],180)
                if not name or key(name) in ('quest name','miniquest name','mini-quest name'):continue
                match=re.match(r'^\s*(\d{1,3})\b',cells[1])
                level=int(match.group(1)) if match and 1<=int(match.group(1))<=132 else None
                self.results.append({'name':name,'level':level,'mini':mini})
            return

def parse_quests(html, require_complete=True):
    parser=QuestTables();parser.feed(html);parser.close()
    rows={}
    for r in parser.results:
        rows[(key(r['name']),r['mini'])]=r
    result=list(rows.values())
    if not result or len(result)>1000 or (require_complete and sum(not r['mini'] for r in result)<50):
        raise ValueError('The page did not contain a recognizable current quest table.')
    return sorted(result,key=lambda r:(r['level'] if r['level'] is not None else 999,key(r['name'])))

def fetch_quests():
    req=Request(WIKI,headers={'User-Agent':'WynnCompanion/0.3.2 (read-only quest catalog)','Accept':'text/html'})
    with build_opener(NoRedirect()).open(req,timeout=12) as r:
        data=r.read(10_000_001)
        if len(data)>10_000_000:raise ValueError('Quest catalog page too large.')
    return parse_quests(data.decode('utf-8',errors='replace'))

def named_list(doc):
    if not isinstance(doc,list):raise ValueError('Catalog unavailable.')
    rows=[]
    for v in doc:
        if not isinstance(v,dict) or not text(v.get('name')):continue
        rows.append({'name':text(v['name']),'level':int_or_none(v.get('level'))})
    if not rows:raise ValueError('Catalog contained no names.')
    return sorted(rows,key=lambda x:(x['level'] if x['level'] is not None else 999,key(x['name'])))

def coord(v):
    if not isinstance(v,dict):return None
    if any(type(v.get(k)) is not int or abs(v[k])>100000 for k in ('x','y','z')):return None
    if not -128<=v['y']<=512:return None
    return {k:v[k] for k in ('x','y','z')}

def schedule_ms(v):
    if not isinstance(v,str):return None
    try:
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        if d.tzinfo is None:return None
        return int(d.timestamp()*1000)
    except (ValueError,OverflowError,OSError):return None

def normalize_events(doc):
    if not isinstance(doc,list):raise ValueError('Unexpected world-event response.')
    rows={}
    for item in doc:
        if not isinstance(item,dict):continue
        name=text(item.get('name')); ident=text(item.get('internalName'),160)
        if not name or not ident:continue
        locations=[]
        for v in item.get('location') or []:
            if not isinstance(v,dict):continue
            p=coord(v.get('event'))
            if p:locations.append({'event':p,'spawn':coord(v.get('spawn')),'reward':coord(v.get('reward'))})
        req=[]
        for r in item.get('requirements') or []:
            if not isinstance(r,dict):continue
            val=r.get('value')
            if isinstance(val,str) or type(val) is int:req.append({'type':text(r.get('type'),80),'value':text(val) if isinstance(val,str) else val})
        rewards={}
        if isinstance(item.get('rewardPerLevel'),dict):
            for lv,vals in item['rewardPerLevel'].items():
                if str(lv).isdigit() and isinstance(vals,list):
                    rewards[str(lv)]=[text(x,180) for x in vals if isinstance(x,str)][:30]
        rows[ident]={'id':ident,'name':name,'level':int_or_none(item.get('level')),
                      'difficulty':text(item.get('difficulty'),40),'length':text(item.get('length'),40),
                      'schedule':schedule_ms(item.get('schedule')),'locations':locations[:40],
                      'requirements':req[:30],'rewards':rewards}
    if doc and not rows:raise ValueError('No recognizable world events.')
    return sorted(rows.values(),key=lambda x:(x['schedule'] is None,x['schedule'] or 0,key(x['name'])))

class Source:
    """Lazy, async, cached data. TTL gates are independent of browser polling."""
    def __init__(self,fetch,ttl,on_update=lambda:None,initial=None,persist=None):
        self.fetch=fetch;self.ttl=ttl;self.on_update=on_update;self.persist=persist
        self.lock=threading.RLock();self.data=initial;self.checked=0;self.due=0;self.busy=False;self.error=''
        self.version=0
    def query(self,version):
        try:
            result=self.fetch();error='';delay=self.ttl
        except Exception as e:
            result=None;error='Source unavailable. Showing last known catalog if available.'
            delay=max(120,e.delay) if isinstance(e,ApiCooldown) else min(self.ttl,300)
        with self.lock:
            self.busy=False
            if self.version!=version:return
            self.due=time.monotonic()+delay
            if result is not None:
                if self.persist:
                    try:self.persist(result)
                    except OSError:error='Catalog read succeeded, but local cache could not be saved.'
                self.data=result;self.checked=int(time.time()*1000)
            self.error=error;self.version+=1
        self.on_update()
    def ensure(self):
        with self.lock:
            if not self.busy and time.monotonic()>=self.due:
                self.busy=True
                threading.Thread(target=self.query,args=(self.version,),daemon=True,name='Wynn content metadata').start()
    def snapshot(self):
        with self.lock:
            return {'data':self.data,'checked':self.checked,'busy':self.busy,'error':self.error,
                    'version':self.version,'nextInMs':max(0,int((self.due-time.monotonic())*1000))}
    def replace(self,data):
        with self.lock:
            if self.persist:self.persist(data)
            self.data=data;self.checked=int(time.time()*1000);self.error='';self.due=time.monotonic()+self.ttl
            self.version+=1
        self.on_update()

def read_quest_cache(path):
    try:
        if not path.is_file() or path.stat().st_size>1_000_000:return None
        raw=json.loads(path.read_text())
        if not isinstance(raw,list) or not raw or len(raw)>1000:return None
        rows=[]
        for v in raw:
            if not isinstance(v,dict) or not text(v.get('name')):return None
            rows.append({'name':text(v['name'],180),'level':int_or_none(v.get('level')),'mini':v.get('mini') is True})
        return rows
    except (OSError,ValueError,TypeError):return None

def outstanding_quests(recorded,catalog):
    if not isinstance(recorded,list) or not isinstance(catalog,list):return None
    completed=set().union(*(quest_aliases(n) for n in recorded)) if recorded else set()
    return [r for r in catalog if not quest_aliases(r['name'],r['mini'])&completed]

def outstanding_named(block,catalog,trials=False):
    if not isinstance(block,dict) or not isinstance(block.get('list'),list) or not isinstance(catalog,list):return None
    completed={key(r['name']) for r in block['list'] if (trials or (r.get('count') or 0)>0)}
    return [r for r in catalog if key(r['name']) not in completed]
