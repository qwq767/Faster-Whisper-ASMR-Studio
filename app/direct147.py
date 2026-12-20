"""Local ChickenRice direct Japanese-to-Chinese, no external text model."""
from pathlib import Path
import sys,os,time,json,datetime,hashlib
root=Path(__file__).resolve().parents[1]
cfg=json.loads((root/'protocol.json').read_bytes())
e=root/'engine'
weights=root/'models/direct'
def digest(f):
 with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def inputs():
 sys.path.insert(0,str(root/'scripts'))
 from jobs147 import VIDEO
 if len(sys.argv)>1: names=sys.argv[1:]
 else:raise SystemExit('未指定音频')
 files=[Path(p).resolve(strict=True)for p in names]
 for f in files:
  if not f.is_file() or f.suffix.lower() not in {'.mp3','.wav','.flac','.m4a','.ogg','.opus'}|VIDEO:raise ValueError(f'不支持的音频：{f}')
 return files

def support():
 sys.path.insert(0,str(root/'scripts'))
 from api097 import api
 p=root/'app/support.py'
 if digest(p)!=json.loads((root/'protocol.json').read_bytes())['tracks']:raise RuntimeError('时间轴模块校验失败')
 return api(p)

def finish(m,seq,scores,opt,spans,holes,use091=True,clear=True):
 # C0: keep the previous no-speech policy. 091: use the calibrated threshold.
 return m.enhance_091(seq,scores if use091 else [0.]*len(seq),opt,spans,clear_gaps=holes if clear else None)[0]

class Capture:
 """Collect existing inner masks in the sequential decoder only. Restore both hooks."""
 def __init__(self,inf,collect):
  self.inf=inf;self.collect=collect;self.frames=[];self.spans=[];self.holes=[];self.scores=[]
  self.cost=0.;self.audio=None
 def __enter__(self):
  import importlib
  fw=importlib.import_module('faster_whisper.transcribe')
  cls=importlib.import_module('faster_whisper_transwithai_chickenrice.vad_manager').WhisperVADOnnxWrapper
  self.fw=fw;self.cls=cls;self.old=fw.get_speech_timestamps;self.forward=cls.audio_forward;self.gen=self.inf._prepared_chunks
  self.local=False;self.probs=None;self.marks=None
  def tap(net,*a,**k):
   y=self.forward(net,*a,**k)
   if self.local:self.probs=y
   return y
  def stamp(*a,**kw):
   self.local=True;self.probs=None
   try:self.marks=self.old(*a,**kw);return self.marks
   finally:self.local=False
  def observed(model,audio,chunks,config):
   self.audio=audio
   for ch,(it,info) in self.gen(model,audio,chunks,config):
    st=time.perf_counter()
    if self.marks is None:raise RuntimeError('inner VAD unavailable')
    l,h=round(ch.start*1000),round(ch.end*1000)
    sr=[(round(z['start']/16),min(h-l,round(z['end']/16)))for z in self.marks if round(z['start']/16)<h-l]
    self.spans.extend((l+a,l+b)for a,b in sr)
    self.holes.extend((l+b,l+c)for (_,b),(c,_)in zip(sr,sr[1:])if c>b)
    if self.collect:
     if self.probs is None:raise RuntimeError('inner probabilities unavailable')
     self.frames.append((l,h,sr,self.probs))
    self.marks=None;self.cost+=time.perf_counter()-st
    def mapped(iterator):
     for s in iterator:
      st=time.perf_counter()
      a=l+round(s.start*1000);b=min(h,l+round(s.end*1000))
      if b>a and a<h:self.scores.append(float(s.no_speech_prob))
      self.cost+=time.perf_counter()-st
      if b>a and a<h and s.text.strip():self.preview(a,b,s.text.strip())
      yield s
    yield ch,(mapped(it),info)
    self.report(ch.end/max(len(audio)/16000,0.001))
  fw.get_speech_timestamps=stamp
  if self.collect:cls.audio_forward=tap
  self.inf._prepared_chunks=observed
  return self
 def __exit__(self,*exc):
  self.fw.get_speech_timestamps=self.old
  self.cls.audio_forward=self.forward
  self.inf._prepared_chunks=self.gen

def fast_candidates(m,frames,audio,outer,protected,seconds):
 """Only mono evidence from the live inner pass. Budget is derived from primary wall time."""
 import numpy as np
 clock=time.perf_counter;start=clock()
 stats=dict(scored=0,warm=0,scans=0,scan_s=0.,qualified=0,proposed=0)
 jobs=[];blocks=[];seen=set()
 def busy(a,b):return any(x.start<b and a<x.end for x in protected)
 for idx,(l,h,sr,pr) in enumerate(frames):
  blocks.append(np.zeros_like(pr))
  if h-l<1200:continue
  bounds=[(0,0)]+list(sr)+[(h-l,h-l)]
  for (_,lo),(hi,_) in zip(bounds,bounds[1:]):
   if hi-lo<1200:continue
   for a in range(lo,hi,6400):
    b=min(a+6400,hi)
    if b-a<400:continue
    x=pr[a//20:(b+19)//20]
    if not len(x):continue
    stats['scored']+=1
    if float(x.sum())<15 or int((x>=.1).sum())<16:continue
    if any(y.start<=l+a and y.end>=l+b for y in protected):continue
    jobs.append((float(x.sum()),idx,lo,hi,a,b))
 stats['warm']=len(jobs)
 cap=min(300,int(seconds*.48));quota=min(30,int(seconds*.065))
 if quota==0:return [],dict(stats,total=clock()-start,limit=quota)
 def scan(i,lo,hi,a,b):
  if (i,a)in seen or b-a<400 or len(seen)>=cap:return
  if clock()-start>seconds*.016:return
  l=frames[i][0];u=max(lo,a-800);v=min(hi,b+800)
  y=audio[(l+u)*16:(l+v)*16]
  if len(y)<6400:return
  seen.add((i,a));t=clock();z=outer.audio_forward(y)
  stats['scan_s']+=clock()-t
  q=z[(a-u)//20:(a-u)//20+(b-a+19)//20]
  blocks[i][a//20:a//20+len(q)]=q
  if (q>.5).sum()>=60 and b<hi:
   scan(i,lo,hi,b,min(b+6400,hi))
 for _,i,lo,hi,a,b in sorted(jobs,reverse=True):
  scan(i,lo,hi,a,b)
 stats['scans']=len(seen)
 ranked=[]
 for i,(l,h,sr,pr) in enumerate(frames):
  if not blocks[i].any():continue
  evidence=np.vstack((pr,blocks[i]))
  group=[]
  for c in m._smart_windows(evidence,h-l,sr,.35,150):
   a,b=c['start'],c['end']
   if busy(l+a,l+b)or b-a<950 or c['strength']<.38:continue
   y=blocks[i][a//20:(b+19)//20]
   mass=float(y.sum())
   if mass<24 or c['peak']<.60:continue
   c['mass']=mass;c['chunk']=i
   for fld in ('start','end','left','right'):c[fld]+=l
   group.append(c)
  for c in group:
   # Repeat calls often come in a pair separated by a short pause.
   neighbor=max((x['mass']for x in group if x['end']<=c['start']<=x['end']+1800),default=0.)
   priority=c['mass']+.55*neighbor
   if priority>=50:ranked.append((priority,c))
 stats['qualified']=len(ranked)
 ranked.sort(key=lambda y:-y[0])
 result=[c for _,c in ranked[:quota]]
 stats.update(proposed=len(result),limit=quota,total=clock()-start)
 return result,stats

def rescue(m,cap,net,outer,primary,raw,budget):
 import numpy as np
 from faster_whisper.audio import pad_or_trim
 from faster_whisper.tokenizer import Tokenizer
 from faster_whisper.transcribe import get_suppressed_tokens
 start=time.perf_counter()
 protected=primary+[x for x,n in zip(raw,cap.scores,strict=True)if n>=.30]
 cand,stats=fast_candidates(m,cap.frames,cap.audio,outer,protected,budget)
 tok=Tokenizer(net.hf_tokenizer,net.model.is_multilingual,task='translate',language='ja')
 prompt=net.get_prompt(tok,previous_tokens=[],without_timestamps=True)
 suppress=get_suppressed_tokens(tok,[-1])
 added=[];audit=[];decode_s=0.
 for j in range(0,len(cand),4):
  if time.perf_counter()-start>budget*.037:break
  batch=cand[j:j+4];arr=[];t=time.perf_counter()
  for c in batch:
   for u,v in [('start','end'),('left','right')]:
    y=cap.audio[16*c[u]:16*c[v]]
    if u=='left' and (c['start'],c['end'])==(c['left'],c['right']):y=np.pad(np.clip(y*1.12,-1.,1.),(2400,0))
    arr.append(pad_or_trim(net.feature_extractor(y),length=3000))
  results=net.model.generate(net.encode(np.stack(arr)),[prompt.copy()for _ in arr],beam_size=1,max_length=80,suppress_blank=True,suppress_tokens=suppress,return_scores=True,return_no_speech_prob=True,repetition_penalty=1.1,sampling_temperature=1.)
  vals=[dict(text=tok.decode(x.sequences_ids[0]).strip(),ns=float(x.no_speech_prob),lp=float(x.scores[0]),tokens=len(x.sequences_ids[0]))for x in results]
  decode_s+=time.perf_counter()-t
  for n,c in enumerate(batch):
   pair=vals[n*2:n*2+2]
   vote,reason=m._smart_confirm(pair)
   if reason=='accept' and any(x['ns']>=.10 or x['tokens']>=40 for x in pair):reason='strict'
   if reason=='accept':
    _,events=m._smart_insert(primary,[dict(**c,views=pair)])
    reason=events[0]['action']
   if reason=='accept' and any(x.start<c['end']+500 and x.end+500>c['start'] for x in added):reason='adjacent'
   if reason=='accept':added.append(m.Segment(c['start'],c['end'],vote))
   audit.append(dict(**c,action=reason,vote=vote,views=pair))
 stats.update(decoded=len(audit),decode_s=decode_s,accepted=len(added),elapsed=time.perf_counter()-start)
 return sorted(added,key=lambda x:x.start),stats,audit

def insert(arr,added):
 return sorted(list(arr)+[x for x in added if not any(y.start<x.end and x.start<y.end for y in arr)],key=lambda x:x.start)

def _edge_trim(m,raw,probs,voice,primary):
 # Only recheck isolated candidates where trailing non-speech broke the old test.
 add=[];events=[]
 for i,(x,p) in enumerate(zip(raw,probs,strict=True)):
  if not .30<=p<.40 or not x.text.strip():continue
  left=raw[i-1]if i else None;right=raw[i+1]if i+1<len(raw)else None
  ok,reason=m._smart_borderline(x,p,voice,left,right)
  if ok or reason!='not_independent_voice':continue
  support=[(a,b)for a,b in voice if a<x.end and b>x.start]
  if len(support)!=1:continue
  a,b=support[0];trim=x.end-b
  if not 400<trim<=1200 or abs(a-x.start)>400:continue
  if b-max(a,x.start)<.80*(x.end-x.start):continue
  if any(a2<b+350 and b2>b for a2,b2 in voice):continue
  y=m.Segment(x.start,b,x.text)
  ok,why=m._smart_borderline(y,p,voice,left,right)
  if ok and any(s.start<y.end and s.end>y.start for s in primary+add):ok=False;why='occupied'
  events.append(dict(i=i,start=x.start,end=x.end,cut=b,p=p,keep=ok,why=why))
  if ok:add.append(y)
 return add,events

def _missing(raw,voice,primary):
 # Exclude ALL raw cues including those vetoed by the no-speech filter.
 from bisect import bisect_left
 ends=[];starts=[];last=-1
 for x in sorted(raw+primary,key=lambda v:v.start):
  last=max(last,x.end);starts.append(x.start);ends.append(last)
 out=[]
 for b,e in sorted(voice):
  if not 1500<=e-b<=16000 or b<0:continue
  j=bisect_left(starts,e)
  if j and ends[j-1]>b:continue
  if out and out[-1][1]>b:continue
  out.append((b,e))
 return out

def _local_decode(net,audio,candidates,primary,m):
 if not candidates:return [],[]
 import numpy as np,re
 from difflib import SequenceMatcher
 from faster_whisper.audio import pad_or_trim
 from faster_whisper.tokenizer import Tokenizer
 from faster_whisper.transcribe import get_suppressed_tokens
 tok=Tokenizer(net.hf_tokenizer,net.model.is_multilingual,task='translate',language='ja')
 prompt=net.get_prompt(tok,previous_tokens=[],without_timestamps=True)
 suppress=get_suppressed_tokens(tok,[-1])
 def norm(s):return ''.join(v for v in s if v.isalnum())
 def valid(d,ms):
  v=norm(d['text'])
  if not (0<=d['ns']<.10 and d['lp']>=-1 and 3<=len(v)<=min(64,ms*.008) and d['tokens']<95):return False
  if re.search(r'[0-9A-Za-z\u3040-\u30ff\ufffd]|(.{1,8})\1\1',v):return False
  return len(re.sub('[啊呀哦嗯哎哈呜唔噢咦哟欸诶哼嘿嘻喔呃]','',v))>=2
 def match(a,b):
  if a==b:return True
  return min(len(a),len(b))>=8 and SequenceMatcher(None,a,b,autojunk=False).ratio()>=.82
 added=[];audit=[]
 for b,e in candidates:
  x=audio[16*b:16*e]
  # Same content, shifted lead-in or mild gain; never import the next speaker's words.
  views=[x,np.pad(x,(3200,1600)),np.pad(np.clip(x*1.15,-1.,1.),(6400,1600))]
  z=net.encode(np.stack([pad_or_trim(net.feature_extractor(v),length=3000)for v in views]))
  pred=net.model.generate(z,[prompt.copy()for v in views],beam_size=1,max_length=96,suppress_blank=True,suppress_tokens=suppress,return_scores=True,return_no_speech_prob=True,repetition_penalty=1.1,sampling_temperature=1.)
  ds=[dict(text=tok.decode(p.sequences_ids[0]).strip(),ns=float(p.no_speech_prob),lp=float(p.scores[0]),tokens=len(p.sequences_ids[0]))for p in pred]
  good=[d for d in ds if valid(d,e-b)]
  agree=[d for d in good if any(d is not t and match(norm(d['text']),norm(t['text'])) for t in good)]
  why='confidence_or_text' if len(good)<2 else 'unstable'
  if agree:
   text=max(agree,key=lambda a:a['lp'])['text'];z=norm(text)
   if any(s.start<e and s.end>b for s in primary+added):why='occupied'
   elif any(s.start<e+2000 and s.end>b-2000 and (z in norm(s.text) or match(z,norm(s.text)))for s in primary+added):why='duplicate'
   else:
    why='accept';added.append(m.Segment(b,e,text))
  audit.append(dict(start=b,end=e,reason=why,views=ds))
 return added,audit

def _prefix_vote(m,audit,primary,jumps):
 """Keep only a stable complete clause before a risky trailing ASCII fragment."""
 import re
 from difflib import SequenceMatcher
 def norm(v):return ''.join(c for c in v if c.isalnum())
 result=list(jumps)
 for ev in audit:
  if ev['reason']!='confidence_or_text':continue
  b=ev['start'];e=ev['end'];views=ev['views']
  if e-b<4000 or len(views)!=3 or any(not 0<=d['ns']<.05 or d['lp']<-.8 or d['tokens']>=95 for d in views):continue
  parts=[]
  for d in views:
   hit=re.fullmatch(r'([^0-9A-Za-z\u3040-\u30ff\ufffd]+[。！？!?…])\s*([A-Z]{2,4}[^A-Za-z0-9]{0,7})',d['text'].strip())
   if not hit:break
   text=hit[1].strip();z=norm(text)
   if not 9<=len(z)<=min(58,(e-b)*.007) or len(norm(hit[2]))>len(z)*.35:break
   if re.search(r'(.{1,8})\1\1',z):break
   parts.append((text,z))
  if len(parts)!=3:continue
  sim=lambda a,c:SequenceMatcher(None,a,c,autojunk=False).ratio()
  strength=[max(sim(z,h)for j,(_,h)in enumerate(parts)if j!=i)for i,(_,z)in enumerate(parts)]
  if max(strength)<.90 or min(strength)<.72:continue
  text,z=max(parts,key=lambda p:sum(sim(p[1],q[1])for q in parts))
  if any(a.start<e and a.end>b for a in primary+result):continue
  if any(a.start<e+2000 and a.end>b-2000 and (z in norm(a.text) or sim(z,norm(a.text))>=.8)for a in primary+result):continue
  result.append(m.Segment(b,e,text))
 return sorted(result,key=lambda a:a.start)

def _place(m,primary,voice,jumps,trimmed):
 """If two separated text anchors recur, split a premature subtitle instead of adding a duplicate."""
 import re
 from difflib import SequenceMatcher
 def compact(text):return ''.join(x for x in text if x.isalnum())
 out=list(primary);taken=[];moves=[]
 for j in jumps:
  anchor=compact(j.text)
  prev=next((i for i in range(len(out)-1,-1,-1)if out[i].end<=j.start),None)
  options=[]
  if prev is not None and len(anchor)>=7:
   s=out[prev]
   if 0<=j.start-s.end<=5000 and s.end-s.start>=3000:
    for match in re.finditer(r'[。！？!?…]+\s*',s.text):
     cut=match.end();left=s.text[:cut];tail=s.text[cut:]
     if len(compact(left))<4 or len(compact(tail))>8*(j.end-j.start)/1000:continue
     z=compact(tail)
     if not z.startswith(anchor[:3]):continue
     for size in range(max(6,len(anchor)-2),min(len(z),len(anchor)+2)+1):
      frag=z[:size]
      if frag[-3:]!=anchor[-3:]:continue
      ratio=SequenceMatcher(None,frag,anchor,autojunk=False).ratio()
      if ratio>=.7:options.append((ratio,cut))
  if options and len({p[1]for p in options})==1:
   _,cut=max(options);prev_end=max([s.end]+[b for a,b in voice if a<=s.end<=b<=j.start and b-s.end<=4000 and b-s.start<=20000])
   if any(x.start<prev_end and x.end>s.end for x in trimmed+taken):prev_end=s.end
   head=m.Segment(s.start,prev_end,s.text[:cut]);tail=m.Segment(j.start,j.end,s.text[cut:])
   assert head.text+tail.text==s.text
   out[prev]=head;taken.append(tail)
   moves.append(dict(before=s._asdict(),head=head._asdict(),tail=tail._asdict(),anchor=j.text))
  else:taken.append(j)
 return insert(out,taken+trimmed),moves

def repair(m,raw,probs,voice,primary,net=None,audio=None):
 start=time.perf_counter()
 trimmed,events=_edge_trim(m,raw,probs,voice,primary);edge_s=time.perf_counter()-start
 start=time.perf_counter();cand=_missing(raw,voice,primary)
 jumps,audit=_local_decode(net,audio,cand,primary,m) if net is not None else ([],[])
 jumps=_prefix_vote(m,audit,primary,jumps)
 jump_s=time.perf_counter()-start
 start=time.perf_counter()
 final,moves=_place(m,primary,voice,jumps,trimmed)
 assert len(final)==len(primary)+len(jumps)+len(trimmed)
 assert all(x.end<=y.start for x,y in zip(final,final[1:]))
 return final,dict(moves=moves,edge_s=edge_s,jump_s=jump_s,insert_s=time.perf_counter()-start,candidates=cand,events=events,local=audit,jumps=[x._asdict()for x in jumps],edges=[x._asdict()for x in trimmed])

def main():
 session=Path(sys.argv.pop(1)).resolve(strict=True)
 if session.parent!=(root/'work').resolve():raise ValueError('会话目录错误')
 arm='P75';fast=False;use091=True
 from concurrent.futures import ThreadPoolExecutor
 io=ThreadPoolExecutor(max_workers=1)
 checked=io.submit(digest,weights/'model.bin')
 print('加载中｜正在校验 P75 并初始化推理库…',flush=True)
 mode=sys.argv.pop(1) if len(sys.argv)>1 and sys.argv[1] in ('--stream','--cpu','--cuda','--serial') else '--cpu'
 device='cuda' if mode=='--cuda' else 'cpu'
 if device=='cpu':
  precision=sys.argv.pop(1);threads=int(sys.argv.pop(1))
  available=(getattr(os,'process_cpu_count',os.cpu_count)() or os.cpu_count() or 1)
  if precision not in ('int8_float32','float32') or not 1<=threads<=min(8,available):raise SystemExit('CPU 参数异常')
  for key in ('CT2_FORCE_CPU_ISA','ONEDNN_MAX_CPU_ISA','DNNL_MAX_CPU_ISA','MKL_ENABLE_INSTRUCTIONS'):os.environ.pop(key,None)
 else:
  precision='bfloat16';threads=0
 if device=='cpu':
  # Do this before importing the inference stack. Never select GPU on a CPU run.
  os.environ['CUDA_VISIBLE_DEVICES']='-1'
  os.environ['CHICKENRICE_PREFETCH']='0'
 else:
  os.environ['CHICKENRICE_PREFETCH']='0'
 os.environ['CHICKENRICE_VAD_REUSE']='1'
 os.environ['CHICKENRICE_OUTER']='stream' if mode=='--cpu' else mode[2:]
 files=inputs()
 if not files:return
 os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
 st=time.perf_counter();os.chdir(e)
 dll=Path(sys.prefix)/'Lib/site-packages/torch/lib'
 if dll.is_dir():
  os.environ['PATH']=str(dll)+os.pathsep+os.environ['PATH'];handle=os.add_dll_directory(str(dll))
 sys.path.insert(0,str(e/'src'))
 if not (weights/'model.bin').is_file():raise FileNotFoundError('未找到 P75 直译权重：'+str(weights))
 pkg=e/'src/faster_whisper_transwithai_chickenrice'
 for k,h in cfg['engine'].items():
  if digest(e/k)!=h:raise RuntimeError('引擎文件异常：'+k)
 if mode=='--cuda':
  sys.path.insert(0,str(root/'runtime/ort-gpu'))
  import onnxruntime as ort
  if 'CUDAExecutionProvider' not in ort.get_available_providers():raise RuntimeError('外层 CUDA 不可用，请启动纯 CPU 版')
 import ctranslate2 as ct
 if device=='cuda' and ct.get_cuda_device_count()==0:raise RuntimeError('未找到 CUDA GPU，请启动纯 CPU 版')
 if precision not in ct.get_supported_compute_types(device):raise RuntimeError('设备不支持 '+precision+'，不会自动降低精度。')
 from faster_whisper_transwithai_chickenrice import infer
 sys.path.insert(0,str(root/'scripts'))
 from jobs147 import Monitor,packet,formats_for,on_screen,preview_rows
 meter=Monitor(session)
 target=Path(meter.plan['folder'])
 if target.parent.resolve()!=(root/'translations').resolve():raise RuntimeError('输出范围错误')
 print('字幕输出目录：',target,flush=True)
 sys.argv=['infer.py','--device',device,'--compute_type',precision,'--task','translate','--model_name_or_path',str(weights),'--generation_config','generation_config.json5','--sub_formats','srt,lrc','--output_dir',str(target),str(files[0])]
 if checked.result()!=cfg['P75']['copy_sha']:raise RuntimeError('冻结权重不符')
 io.shutdown(wait=True)
 print('加载中｜正在加载 P75 与语音检测器…',flush=True)
 inf=infer.Inference(infer.parse_arguments())
 if not inf.vad_injected or not inf._should_use_smart_split() or inf.generation_config['task']!='translate':raise RuntimeError('未启用原生直译与智能分段')
 cls,_=infer._require_faster_whisper()
 net=cls(inf.model_name_or_path,device=inf.device,compute_type=inf.compute_type,local_files_only=True,cpu_threads=threads)
 if device=='cpu':print(f'CPU 主译 | {threads} threads | {net.model.compute_type} | ISA auto',flush=True)
 actual=str(net.model.device);actual_precision=str(net.model.compute_type)
 if (actual,actual_precision)!=(device,precision):raise RuntimeError(f'实际推理设备或精度不符：{actual} / {actual_precision}')
 outer=inf.vad_manager.get_model('whisper_vad').wrapper
 expected='CUDAExecutionProvider' if device=='cuda' else 'CPUExecutionProvider'
 if outer is None or outer.session.get_providers()[0]!=expected:raise RuntimeError('外层 VAD 实际设备与选择不一致')
 print(f'主模型：{actual.upper()} / {actual_precision}；外层：{expected}；内层：CPU',flush=True)
 active=hasattr(inf,'_can_prefetch') and inf._can_prefetch(inf.generation_config,2)
 print('外层 VAD：',getattr(inf,'outer_mode','A2 serial'),'；内层预取：',active,flush=True)
 policy=arm+' + 135' if use091 else '原权重（原无对白策略）'
 print('105',policy,'多段时间轴+15秒清屏；保守补偿',fast,flush=True)
 packet_rows=[]
 m=support()
 print(f'加载 {time.perf_counter()-st:.2f} 秒，精度 {inf.compute_type}',flush=True)
 try:
  for i,f in enumerate(files,1):
   number=meter.begin(i,f)
   shift=meter.it['offset']
   def emit(kind,**payload):
    print('\n@@HC147@@'+json.dumps(dict(kind=kind,track=number,**payload),ensure_ascii=True,default=int),flush=True)
   ms=round(meter.it['seconds']*1000)
   emit('begin',total=ms)
   folder=target/f'{number:03d}';folder.mkdir()
   prefix=folder/f.stem
   job=infer.InferenceTask(str(f),str(prefix),list(formats_for(f)))
   st=time.perf_counter()
   with Capture(inf,fast)as cap:
    cap.preview=lambda a,b,text:emit('cue',start=max(0,a+shift),end=max(1,b+shift),text=text,progress10=round(950*(meter.plan['prior']+meter.done+min(ms,b)/1000)/meter.plan['total']))
    def cursor(q):
     meter.update(q)
     emit('position',end=round(min(q,1)*ms))
    cap.report=cursor
    segs,info=inf._transcribe_smart_chunks(net,job)
   if len(segs)!=len(cap.scores):raise RuntimeError('时间轴与概率不一致')
   raw=[m.Segment(s.start,s.end,s.text)for s in segs];opt=inf.segment_merge_options
   duration=time.perf_counter()-st
   tm=time.perf_counter()
   clear=finish(m,raw,cap.scores,opt,cap.spans,cap.holes,use091,True)
   clear_s=time.perf_counter()-tm
   adds=[];stats={};audit=[]
   if fast:
    adds,stats,audit=rescue(m,cap,net,outer,clear,raw,duration)
   final=insert(clear,adds)
   if use091 and not fast:
    final,stats=repair(m,raw,cap.scores,cap.spans,clear,net,cap.audio)
   wall=time.perf_counter()-st
   for ext in formats_for(f):inf.sub_writers[ext](on_screen(final,shift),str(prefix)+'.'+ext)
   print(f'{i}/{len(files)} {f.name} | {len(final)} 条 | {wall:.2f} 秒 | 补偿 {len(adds)}',flush=True)
   packet_rows.append(dict(path=str(f),prefix=str(prefix),speech=cap.spans,rows=[dict(start=j.start,end=j.end,text=j.text)for j in final]))
   emit('track',rows=preview_rows(packet_rows[-1]['rows'],shift),total=ms)
   meter.commit(packet_rows[-1])
   del cap
 finally:
  if hasattr(inf,'close_prefetch'):inf.close_prefetch()
  infer.uninject_vad()
 if packet_rows:packet(meter.plan,session)
 print(arm+' + 135 完成：',target,flush=True)
if __name__=='__main__':main()
