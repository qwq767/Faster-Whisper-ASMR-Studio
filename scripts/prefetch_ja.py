from pathlib import Path
import sys,os,time,json,hashlib,collections
E=Path(__file__).resolve().parents[1];O=Path(sys.argv[1]);cpu=sys.argv[2]=='--cpu'
def read(p):return json.loads(p.read_bytes())
def sha(p):
 with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
pin=read(E/'protocol.json')
boot=time.perf_counter()
import wave

os.environ.update(TRANSFORMERS_OFFLINE='1',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
lib=Path(sys.prefix)/'Lib/site-packages/torch/lib';handle=os.add_dll_directory(str(lib));os.environ['PATH']=str(lib)+os.pathsep+os.environ['PATH']
from faster_whisper import WhisperModel
from faster_whisper.tokenizer import Tokenizer
from faster_whisper.transcribe import get_suppressed_tokens
from faster_whisper.audio import pad_or_trim,decode_audio
import numpy as np
root=E/'models/ja';assert sha(root/'model.bin')==pin['ja']
from concurrent.futures import ThreadPoolExecutor
def wait_signal(stage,name):
 start_wait=time.perf_counter()
 while not (stage/(name+'.go')).exists():
  if (stage/'stop').exists():sys.exit(0)
  if time.perf_counter()-start_wait>1800:raise TimeoutError(name)
  time.sleep(.015)
 return time.perf_counter()

audio=Path(read(O/'source.json')['audio'])
def stereo():
 sig=sha(audio)
 return sig,decode_audio(str(audio),sampling_rate=16000,split_stereo=True)
early=ThreadPoolExecutor(max_workers=1)
stereo_job=early.submit(stereo)
net=WhisperModel(str(root),device='cpu' if cpu else 'cuda',compute_type='int8' if cpu else 'bfloat16',local_files_only=True)
tok=Tokenizer(net.hf_tokenizer,net.model.is_multilingual,task='transcribe',language='ja')
prompt=net.get_prompt(tok,previous_tokens=[],without_timestamps=True)
suppress=get_suppressed_tokens(tok,[-1])

loaded=time.perf_counter()
sig,(left_buf,right_buf)=stereo_job.result()
early.shutdown()
ready=time.perf_counter()
beg=wait_signal(O,'ja')
meta=read(O/'primary.json');assert sha(O/'media.json')==meta['media'] and sha(O/'blind.json')==meta['sha']
data={x['k']:x for x in read(O/'blind.json')}
media=read(O/'media.json')
targets={};extra={}
for scope in [None]:
 f=O
 targets.update(read(f/'expanded.json'));extra.update(read(f/'rare.json'))
# Revisit only if retesting adds independent local evidence: uncertain short name or solitary address.
def short(k):
 x=data[k];p=targets[k];s=x['text'].strip()
 return x['split']=='mp3' and len(p['src'])==2 and min(p['score'])>=.6 and len(s)<=5 and x['voiced']<=3300
special=set(extra)|{k for k in targets if short(k)}
focus=collections.defaultdict(list)
for k in sorted(set(targets)|special):
 x=data[k]
 if x['split']=='mp3':focus[x['stream']].append(k)
print(len(focus),sum(map(len,focus.values())),len(special),sorted(special),flush=True)
speech=read(O/'speech.json')
def decode(stream):
 item=media[stream];p=Path(item['path']);assert p==audio and sig==item['sha']
 L,R=left_buf,right_buf
 assert len(L)==len(R) and len(L)>0
 result=[]
 for k in focus[stream]:
  x=data[k];a=x['start'];b=x['end']
  views=[]
  if k in targets:views.extend([(0,a,b),(1,a-380,b+380)])
  if k in special:views.extend([(2,a-300,b+300),(3,a-1250,b+500),(4,a-500,b+500),(5,a-500,b+500)])
  if k in special and (len((extra.get(k) or targets[k])['src'])==1 or (x['voiced']<3000 and b-a>3500)):
   blocks=[(ll,hh)for ll,hh in speech[stream] if ll<b and hh>a]
   if blocks:
    left,right=max(blocks,key=lambda w:min(w[1],b)-max(w[0],a))
    r=min(right,b)
    views.extend([(6,a-260,min(b+250,r+270)),(7,a-90,r+50),(8,a-500,r+360),(9,a-260,r+240),(10,a-260,r+240)])
  for j,l,h in views:
   l=max(0,l*16);h=h*16
   y=L[l:h].copy() if j in (4,9) else R[l:h].copy() if j in (5,10) else .5*(L[l:h]+R[l:h])
   result.append((k,j,y))
 return result
pool=ThreadPoolExecutor(max_workers=3)
jobs=[pool.submit(decode,u)for u in sorted(focus,key=lambda u:len(focus[u]))]

load_s=time.perf_counter()-boot
batch=[];res=[];infer_s=0
def flush():
 global infer_s
 if not batch:return
 st=time.perf_counter()
 enc=net.encode(np.stack([z for k,j,z in batch]))
 rr=net.model.generate(enc,[prompt.copy()for _ in batch],beam_size=1,max_length=112,suppress_blank=True,suppress_tokens=suppress,return_scores=True,return_no_speech_prob=True,repetition_penalty=1.04,no_repeat_ngram_size=4)
 for (k,j,_),q in zip(batch,rr,strict=True):
  res.append(dict(id=k,view=j,ja=tok.decode(q.sequences_ids[0]).strip(),lp=round(float(q.scores[0]),4),ns=round(float(q.no_speech_prob),5)))
 batch.clear()
 infer_s+=time.perf_counter()-st
 print(len(res),flush=True)
for task in jobs:
 for k,j,y in task.result():
  target=.064 if j==0 else .105 if j==1 else .072
  gain=min(18,target/max(.00001,float(np.sqrt(np.mean(y*y)))),.93/max(.00001,float(np.max(np.abs(y)))))
  batch.append((k,j,pad_or_trim(net.feature_extractor(y*gain),length=3000)))
  if len(batch)>=(4 if cpu else 16):flush()
flush();pool.shutdown()
timing=dict(total=time.perf_counter()-boot,load=load_s,model_forward=infer_s,tracks=len(jobs),views=len(res),extra=sum(v['view']>1 for v in res))
print(timing)
(O/'time_trim.json').write_text(json.dumps(timing),'utf8')
(O/'views_trim.json').write_text(json.dumps(res,ensure_ascii=False),'utf8')

(O/'ja.timing').write_text(json.dumps(dict(load=loaded-boot,ready=ready-boot,infer=time.perf_counter()-beg,forward=infer_s,views=len(res))),encoding='utf8')

(O/'ja.ready').touch()
