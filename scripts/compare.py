from api097 import *
def play(p,rows,plans,recover):
 model=api(p);opt.enabled=False
 result={};why={}
 start=time.perf_counter()
 for x in rows:
  k=x['k'];raw=x['text']
  if not raw.strip():assert k not in plans and k not in recover;continue
  opt.name_lock_evidence=lambda i,seg:(k,x['group'],plans[k])if k in plans else None
  opt.name_repair=lambda i,seg:(k,x['group'],x['stream'],recover[k])if k in recover else None
  src=Segment(x['start'],x['end'],raw)
  final,log=model.enhance_091([src],[x['prob']],opt)
  assert len(final)==1 and final[0][:2]==src[:2]
  if final[0].text!=raw:
   dec=log[-1]
   if 'repair111'in dec:
    p1=recover[k];a,b=p1['span'];dst=p1['dst']
    why[k]=[dec['repair111'],a,b,dst]
   else:
    p1=plans[k];a,b=p1['a'],p1['b'];dst=p1['role']['dst']
    why[k]=[p1['why'],a,b,dst]
   assert final[0].text==raw[:a]+dst+raw[b:]
   result[k]=final[0].text
 return result,why,time.perf_counter()-start
