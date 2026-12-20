from pathlib import Path
import os,sys,json,hashlib,subprocess,time,collections
here=Path(__file__).resolve().parents[1]
root=here/'models'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
cfg=dict(threshold=.35)
assert sha(root/'uie/config.json')=='816279e5c9af3dddf34f30d1308e1fc2d48fa80d9406ce9a4698084f50d0cb99'
assert sha(root/'uie/vocab.txt')=='8b99e7ded859fe015d33329c4a6d75cfba7784cfe8d82db7551fbf481f262fbb'
start=time.perf_counter()
src=Path(sys.argv[1]);dst=Path(sys.argv[2])
assert not dst.exists() and src!=dst
def wait_signal(stage,name):
 start_wait=time.perf_counter()
 while not (stage/(name+'.go')).exists():
  if (stage/'stop').exists():sys.exit(0)
  if time.perf_counter()-start_wait>1800:raise TimeoutError(name)
  time.sleep(.015)
 return time.perf_counter()
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false',USE_TF='0',USE_FLAX='0')
import statistics
load_start=time.perf_counter()
import torch,transformers
from torch import nn
from safetensors.torch import load_file
from transformers import BertTokenizerFast,ErnieConfig,ErnieModel
torch.set_num_threads(4);torch.set_num_interop_threads(1)
folder=root/'uie'
assert sha(folder/'model.safetensors')=='eccb0b51ab4ab2f434653e1a77313517ea802a25df5dd6215f40ddaa4684d6b0'
config=ErnieConfig(**read(folder/'config.json'))
class Nano(nn.Module):
 def __init__(self):
  super().__init__()
  self.encoder=ErnieModel(config)
  self.linear_start=nn.Linear(config.hidden_size,1);self.linear_end=nn.Linear(config.hidden_size,1)
 def forward(self,**x):
  h=self.encoder(**x).last_hidden_state
  return torch.cat([self.linear_start(h),self.linear_end(h)],dim=-1).sigmoid()
model=Nano()
weights={k.replace('.gamma','.weight').replace('.beta','.bias'):v for k,v in load_file(folder/'model.safetensors',device='cpu').items()}
info=model.load_state_dict(weights,strict=True);device='cpu' if sys.argv[3]=='--cpu' else 'cuda';model.eval().to(device)
tokens=(folder/'vocab.txt').read_text(encoding='utf-8').splitlines()
ids={x:i for i,x in enumerate(tokens)}
tok=BertTokenizerFast(vocab=ids,do_lower_case=True)
mapping=tok.get_vocab()
print('vocab actual, logical, unique, embeddings, unknown',tok.vocab_size,len(tokens),len(ids),config.vocab_size,tok.unk_token_id,flush=True)
assert len(ids)==len(mapping) and all(0<=i<config.vocab_size and tokens[i]==x for x,i in mapping.items())
assert tok.cls_token_id==1 and tok.sep_token_id==2 and tok.pad_token_id==0 and tok.unk_token_id==ids['[UNK]']
load_time=time.perf_counter()-load_start
performance=dict(params=sum(p.numel()for p in model.parameters()),weights=len(weights),load_seconds=load_time,transformers=transformers.__version__,torch=torch.__version__,model='Casually/uie-nano@ac5edf22b990f836082fbbad00182c6a934d3527',device=str(next(model.parameters()).device),threads=torch.get_num_threads(),sha=sha(folder/'model.safetensors'))
print(performance,info,flush=True)
@torch.inference_mode()
def extract(prompt,texts):
 result=[];maxlen=0
 for j in range(0,len(texts),64):
  batch=texts[j:j+64]
  z=tok([prompt]*len(batch),batch,return_offsets_mapping=True,padding=True,truncation=False,return_tensors='pt')
  offsets=z.pop('offset_mapping').tolist()
  maxlen=max(maxlen,z['input_ids'].shape[1]);assert maxlen<=512
  probs=model(**z.to(device)).tolist()
  for ix,seq in enumerate(probs):
   sid=z.sequence_ids(ix);spans=[];left=None
   for i,(p,q)in enumerate(seq):
    if sid[i]!=1:continue
    if p>cfg['threshold']:left=i
    if q>cfg['threshold']and left is not None:
     l=offsets[ix][left][0];h=offsets[ix][i][1]
     if h>l:spans.append([l,h,round(seq[left][0],5),round(q,5)])
     left=None
   result.append(spans)
 return result,maxlen
import re
from collections import defaultdict
import re
out=dst.parent
ready=time.perf_counter()
beg=wait_signal(out,'ner')
entries=read(src)
result=[];timing={'load':time.perf_counter()-start}
for group in ['mp3','clip']:
 st=time.perf_counter()
 data=[x for x in entries if x['split']==group and x['text'].strip()]
 texts=[x['text']for x in data]
 predictions=[extract(pr,texts)[0] for pr in ('人名','人物')]
 for x,*seq in zip(data,*predictions,strict=True):
  table={}
  for j,z in enumerate(seq):
   for a,b,p,q in z:
    table.setdefault((a,b),[0,0])[j]=min(p,q)
  for (a,b),prob in table.items():
   src=x['text'][a:b]
   if re.fullmatch('[一-龥]{1,5}',src):
    result.append(dict(k=x['k'],a=a,b=b,src=src,score=prob))
 timing[group]=time.perf_counter()-st
 print(group,len(result),timing,flush=True)
dst.write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
(out/'ner_time.json').write_text(json.dumps(timing),encoding='utf8')

(out/'ner.timing').write_text(json.dumps(dict(load=ready-start,infer=time.perf_counter()-beg)),encoding='utf8')

(out/'ner.ready').touch()
