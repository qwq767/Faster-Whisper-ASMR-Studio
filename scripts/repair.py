"""Local extensions to 110. The speech pass has no path, identity code or reference inputs."""
from lock import *
from nom111 import rhyme
def hira(w):
 return ''.join(chr(ord(c)-96) if 'ァ'<=c<='ヶ' else c for c in w)
def support(r):
 return set(r['support'])
def audible(r,v,weak=False):
 if v['ns']>=.08 or v['lp']<(-1.02 if weak else -.80):return False
 s=v['ja']
 for name in r['forms']:
  if vocal(name):
   if weak and hira(name) in hira(s):return True
   if re.search(r'(?<![ァ-ヺー])'+re.escape(name)+r'ン?(?![ァ-ヺー])',s):return True
  elif name in terms(s):return True
 return False
def protect(s):
 return re.search('不爱理|爱理不理|爱理没理|节奏|响声|声音|影响|回响|音响|地名|酒店|学校名|机场|作品名|品牌|标题|公司|歌曲|街道',s)
def make(data,base,expanded,raw,rare,views):
 from collections import Counter
 core={k:[v for v in views[k]if v['view']<2]for k in expanded}
 cast,old,_=propose(data,base,expanded,core)
 result={};events=[];choice={}
 def accept(k,r,p,mode,proof,why):
  x=data[k];s=x['text'];src=p['src']
  if src==why and mode!='vote':return
  if s.count(src)!=1 or forbidden(s,p['a'],p['b']) or protect(s):return
  if not r['locked'] or src in r['veto'] or (why in s and src!=why):return
  if len(set(proof)-{k})<2 or not all(data[z]['split']=='mp3' and data[z]['group']==x['group'] for z in proof):return
  if any(q['id']!=r['id'] and (src==q['dst'] or src in q['aliases'] or any(f in v['ja'] for v in views[k]for f in q['forms'])) for q in cast[x['group']]):return
  result[k]=dict(k=k,group=x['group'],stream=x['stream'],span=[p['a'],p['b']],src=src,dst=why,anchor=r['id'],mode=mode,proof=sorted(set(proof)),body=hashlib.sha256(s.encode()).hexdigest(),start=x['start'],end=x['end'])
 # The uniform sampling cap for audio is NOT a vote cap. Count unsampled high-confidence NER too.
 valid_ne=derive(data,raw)
 for g,rr in cast.items():
  for r in rr:
   if not r['locked']:continue
   credible={s for s,h in r['aliases'].items() if len(h['double'])>=2 and s not in r['veto']}
   counts=Counter(p['src']for k,p in valid_ne.items() if data[k]['group']==g and data[k]['split']=='mp3' and p['src'] in credible)
   name=r['dst'];top=counts.most_common()
   if top and name in credible and r['anchor']!=name:
    s,n=top[0]
    if n>=4 and n>=1.5*max(1,counts[name]) and n>sum(counts.values())/2 and pron(s)==pron(name):name=s
   choice[r['id']]=name
   events.append(dict(g=g,anchor=r['id'],before=r['dst'],after=name,count=dict(counts)))
   if name==r['dst']:continue
   for k,p in expanded.items():
    if data[k]['group']!=g or p['src'] not in r['aliases']:continue
    if k in old and old[k]['role']['id']==r['id']:
     accept(k,r,p,'vote',r['support'],name)
    elif p['src']==r['dst'] and min(p['score'])>=.6 and len(r['aliases'][p['src']]['double'])>=3:
     if not all(readings(r,core[k])):continue
     accept(k,r,p,'vote',r['support'],name)
 # Margin: single glyph needs both channels, multiple independent contexts & duplicated NER.
 for k,p in (expanded|rare).items():
  x=data[k];s=x['text'];src=p['src'];vv=[v for v in views[k]if 2<=v['view']<=5]
  if len(vv)<4 or k in old or k in result or x['split']!='mp3' or x['voiced']<300:continue
  pool=[r for r in cast.get(x['group'],[]) if r['locked']]
  if len(pool)<2:continue
  hits=[]
  for r in pool:
   if len(support(r))<4 or src in r['veto'] or src==r['dst']:continue
   if any(q!=r and (src in q['aliases']or src==q['dst']or any(audible(q,v,True)for v in vv))for q in pool):continue
   strong={v['view']for v in vv if audible(r,v)}
   if p.get('via')=='short' and len(src)==1 and min(p['score'])>=.73 and strong>={2,3,4,5} and s.startswith(src+'也'):
    hits.append((r,'one-glyph',r['support']))
   elif p.get('via')=='tail' and len(src)>=2 and len(strong)>=3 and {2,3}&strong and {4,5}&strong:
    if any(rhyme(src)==rhyme(n) and len(h['double'])>=2 for n,h in r['aliases'].items()):hits.append((r,'tail',r['support']))
   elif len(src)==2 and s.startswith(src) and len(s)<=5 and min(p['score'])>=.6:
    witnesses=set()
    for n,h in r['aliases'].items():
     if n in r['veto'] or pron(n)!=pron(src) or not h['double']:continue
     witnesses.update(h['double']+h['partial'])
    witnesses.discard(k)
    if len(witnesses)>=2 and any(audible(r,v,True)for v in vv) and not any(pron(src)==pron(n)for q in pool if q!=r for n in q['aliases']):hits.append((r,'short-phrase',witnesses))
  if len(hits)==1:
   r,why,proof=hits[0];accept(k,r,p,why,proof,choice[r['id']])
 # A rare single-character call can transfer ONLY from a 4/4 independent occurrence.
 # Require the same complete address construction, on a different track, then two
 # additional VAD-bounded matches (mixed + at least one isolated channel).
 strong_single=[(k,z)for k,z in result.items() if z['mode']=='one-glyph']
 for k,u in rare.items():
  if k in result or u['via']!='short' or min(u['score'])<.8 or not data[k]['text'].startswith(u['src']+'也'):continue
  x=data[k];pool=cast.get(x['group'],[])
  refs=[(j,z) for j,z in strong_single if z['src']==u['src'] and z['group']==x['group'] and z['stream']!=x['stream']]
  if len({z['anchor']for j,z in refs})!=1:continue
  role=next(r for r in pool if r['id']==refs[0][1]['anchor'])
  hit={v['view']for v in views[k]if v['view']>=6 and audible(role,v) and v['lp']>-.55}
  if hit&{6,7,8} and hit&{9,10} and all(not any(audible(q,v,True)for v in views[k])for q in pool if q!=role):
   accept(k,role,u,'trimmed-name',list(role['support'])+[j for j,z in refs],choice[role['id']])
 return old,result,events
