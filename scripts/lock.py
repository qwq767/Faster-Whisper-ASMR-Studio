"""Two-pass offline name locks. Training, paths, metadata, reference labels and human rosters not used."""
from induce import *
from expand import pron,forbidden
from fast_nom import derive
from collections import defaultdict,Counter

def valid(v):
 return v['ns']<.1 and v['lp']>=-.8
def distinct(data,ids):
 keep=[]
 for k in sorted(set(ids),key=lambda k:(data[k]['stream'],data[k]['start'],k)):
  if all(data[j]['stream']!=data[k]['stream']or abs(data[j]['start']-data[k]['start'])>=3500 for j in keep):keep.append(k)
 return keep
def readings(r,vs):
 return [any(f in terms(v['ja']) for f in r['forms']) and valid(v)for v in vs]
def groupid(x,solo):
 return x['stream'] if solo else x['group']
def lock(data,base,targets,views,solo=False):
 # 109 elects once per evidence group. No later update can move the spelling or create a second identity.
 roles=build(data,base,views,solo)
 for g,pool in roles.items():
  mp=[k for k in targets if data[k]['split']=='mp3' and groupid(data[k],solo)==g]
  owner=defaultdict(set)
  for r in pool:
   r['forms']=r['forms'][:];r['locked']=True
   r['id']=hashlib.sha256((g+'|'+r['anchor']).encode()).hexdigest()[:12]
   r['bridges']={};r['aliases']={};r['veto']=[]
   owner[r['dst']].add(r['id'])
  # Two separate MP3 utterances of the SAME recognized Chinese name must show
  # a cross-view spelling alternation; forbid contradictory cooccurrence.
  occupied={f for r in pool for f in r['forms']};bridge=defaultdict(lambda:defaultdict(list))
  for r in pool:
   if len(r['support'])<4:continue
   for k in mp:
    u=targets[k];vs=views[k]
    if u['src']!=r['dst'] or not all(map(valid,vs)) or u.get('homophone'):continue
    if sum(readings(r,vs))!=1:continue
    j=readings(r,vs).index(False)
    unlike=terms(vs[j]['ja'])-terms(vs[1-j]['ja'])-occupied
    if len(unlike)!=1:continue
    form=next(iter(unlike))
    if re.fullmatch('[一-龥々]{2,4}|[ァ-ヺー]{2,5}',form):bridge[form][r['id']].append(k)
  for form,who in bridge.items():
   if len(who)!=1:continue
   ident=next(iter(who));support=distinct(data,who[ident])
   if len(support)<2:continue
   r=next(r for r in pool if r['id']==ident)
   if any(form in terms(v['ja'])and occupied&terms(v['ja']) for k in mp for v in views[k]):continue
   if not any(targets[k]['src']==r['dst'] and form in good(views[k]) for k in mp):continue
   r['bridges'][form]=support;r['forms'].append(form)
  # Look also at anchors suppressed by upstream Chinese spelling deduplication.
  # If disjoint repeated readings compete for the same Chinese alias, quarantine it.
  rivals=defaultdict(lambda:defaultdict(list))
  for k in mp:
   for f in good(views[k]):rivals[targets[k]['src']][f].append(k)
  for r in pool:
   for name in set(r['cn'])|{r['dst']}:
    for f,keys in rivals[name].items():
     if f in r['forms'] or len(distinct(data,keys))<2:continue
     if all(not any(readings(r,views[k])) for k in keys):
      owner[name].add('unresolved:'+f)
  # Learn aliases from original observations only. No propagation from generated edits.
  for k in mp:
   u=targets[k];vs=views[k]
   for r in pool:
    cnt=sum(readings(r,vs))
    if cnt:
     owner[u['src']].add(r['id'])
     h=r['aliases'].setdefault(u['src'],dict(double=[],partial=[]))
     h['double' if cnt==2 else 'partial'].append(k)
  for r in pool:
   for s,h in r['aliases'].items():
    h['double']=distinct(data,h['double']);h['partial']=distinct(data,h['partial'])
    if len(owner[s])!=1:r['veto'].append(s)
   r['locked']=len(owner[r['dst']])==1 and len(r['support'])>=3 and not any(q is not r and (set(q['support'])&set(r['support']) or q['dst']==r['dst'])for q in pool)
   r['veto']=sorted(set(r['veto'])|{s for s in owner if len(owner[s])>1})
 return roles
def propose(data,base,targets,views,solo=False,transfer=True):
 roles=lock(data,base,targets,views,solo);pr={};audit=[]
 for k,u in targets.items():
  row=data[k];g=groupid(row,solo);pool=roles.get(g,[])
  if not pool:continue
  src=u['src'];s=row['text'];a=u['a'];b=u['b'];vs=views[k]
  if forbidden(s,a,b) or s[a:b]!=src or len(src)<2 or s.count(src)!=1:continue
  if sum(s.count(x) for x in {c for q in pool for c in list(q['aliases'])+[q['dst']]} if x!=src and x not in src):continue
  choices=[]
  for r in pool:
   if not r['locked'] or src in r['veto'] or src==r['dst'] or r['dst'] in s:continue
   if any(q!=r and (src in q['aliases']or src==q['dst']or any(readings(q,vs)) or any(pron(src)==pron(z) for z in q['aliases']))for q in pool):continue
   if any(f in v['ja'] for q in pool if q!=r for f in q['forms']for v in vs):continue
   if len(vs)!=2 or any(v['ns']>=.10 for v in vs):continue
   hit=sum(readings(r,vs))
   strength=min(u['score'])
   st=r['aliases'].get(src,{'double':[],'partial':[]})
   double=[j for j in st['double']if j!=k];partial=[j for j in st['partial']if j!=k]
   way=None;proof=[]
   if hit==2 and all(sum(v['ja'].count(f) for f in r['forms'])==1 for v in vs):
    if not u.get('homophone')or pron(src)==pron(r['dst']):
     way='acoustic';proof=[k]
   elif transfer and len(r['support'])>=4:
    if len(double)>=2 and (strength>=.65 or (hit==1 and u.get('homophone')and pron(src)==pron(r['dst']))):
     way='alias';proof=double
    elif hit==1 and double and strength>=.50:
     way='alias+voice';proof=double
    elif strength>=.60 and min(v['lp']for v in vs)>=-.85:
     for other,h in r['aliases'].items():
      if src==other or other in r['veto'] or pron(src)!=pron(other) or not h['double']:continue
      if len(set(h['double']+h['partial']))<2:continue
      # A clipped kana suffix is not sufficient without homophone and target corroboration.
      if any(vocal(f)and re.search(r'(?<![ァ-ヺー])'+re.escape(f)+r'ン?(?=[^ァ-ヺー]|$|エッチ)',v['ja']) for f in r['forms']for v in vs):
       way='phonetic+voice';proof=h['double']+h['partial'];break
   if way:
    choices.append(dict(group=g,role=r,src=src,a=a,b=b,views=vs,exclude=[f for q in pool if q!=r for f in q['forms']],why=way,proof=proof,score=u['score'],extra=bool(u.get('homophone')),bodyhash=hashlib.sha256(s.encode()).hexdigest()))
  if len(choices)==1:pr[k]=choices[0]
  else:audit.append([k,src,'ambiguous'if choices else 'no sufficient evidence'])
 return roles,pr,audit
