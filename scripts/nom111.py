from expand import *
def rhyme(s):
 return tuple(re.sub('(?<=[aeiou])ng?$','',p) for p in pron(s))
def select(data,ner):
 direct=derive(data,ner)
 group=collections.defaultdict(list)
 for k,p in direct.items():
  x=data[k]
  if x['split']=='mp3':group[x['group'],p['src']].append(k)
 base={k:u for k,u in direct.items() if data[k]['split']=='clip'}
 for (g,word),keys in group.items():
  if max(len(v)for (gg,_),v in group.items() if g==gg)<2:continue
  for k in (keys if len(keys)<=6 else [keys[round((len(keys)-1)*j/5)]for j in range(6)]):base[k]=direct[k]
 grow=extra(data,ner,base)
 old={(data[k]['group'],x['src']) for k,x in base.items() if data[k]['split']=='mp3'}
 expanded=base|{k:x for k,x in grow.items() if (data[k]['group'],x['src'])not in old}
 return base,expanded
def rare(data,ner,expanded):
 # Only expand risk spans. No role labels, no listed aliases, no per-track constants.
 risk={};vocab=collections.defaultdict(set)
 for k,p in expanded.items():
  x=data[k]
  if x['split']=='mp3':vocab[x['group']].add(p['src'])
 singles=collections.Counter((data[p['k']]['group'],p['src'])for p in ner if len(p['src'])==1 and min(p['score'])>.7 and data[p['k']]['split']=='mp3')
 for p in ner:
  k=p['k'];x=data[k];s=x['text'];g=x['group']
  if k in expanded or x['split']!='mp3' or min(p['score'])<.73 or x['end']-x['start']>11500:continue
  if len(p['src'])==1 and singles[g,p['src']]>=2 and p['a']==0 and re.match('[也你妳要就来还真啊，、？]',s[1:]) and p['src']not in '他她我你它谁哥姐叔爸妈君神人好真是哦嗯啊来去那这就有又':risk[k]=dict(**p,via='short')
 for k,x in data.items():
  if k in expanded or k in risk or x['split']!='mp3'or not 350<=x['end']-x['start']<=11500:continue
  s=x['text'];g=x['group'];m=re.search(r'(?:^|[\s，、。！？…])([一-龥]{2})[！？～。…？~]*$',s)
  if not m or forbidden(s,m.start(1),m.end(1)):continue
  src=m[1]
  if any(len(w)==2 and w!=src and rhyme(src)==rhyme(w) and set(src)&set(w) for w in vocab[g]):
   risk[k]=dict(k=k,a=m.start(1),b=m.end(1),src=src,score=[0,0],via='tail')
 return risk
