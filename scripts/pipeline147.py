"""Single-GPU single-file prefetch. Per-invocation processes, no persistent weights, no transcript cache."""
import subprocess,os,sys,tempfile,json,time,contextlib,shutil
from pathlib import Path
import run
from api097 import save,load
E=Path(__file__).resolve().parents[1]
pin=load(E/'protocol.json')
def room(f):
    if f.stat().st_size>180*1024**2:return False
    try:
        smi=Path(os.environ['SystemRoot'])/'System32/nvidia-smi.exe'
        if not smi.is_file():smi=shutil.which('nvidia-smi')
        n=int(subprocess.check_output([str(smi),'--query-gpu=memory.free','--format=csv,noheader,nounits','-i','0'],timeout=5,creationflags=subprocess.CREATE_NO_WINDOW).decode().splitlines()[0].strip())
        print('GPU free MiB',n,flush=True)
        return n>=10240
    except Exception:return False
class Runner:
 def __init__(self,stage):
  self.stage=stage;self.jobs={};self.profile={};self.start=time.perf_counter()
 def elapsed(self):return round(time.perf_counter()-self.start,4)
 def launch(self,name,py,script,*args):
  self.jobs[name]=subprocess.Popen([str(py),'-I','-B','-X','utf8',str(script),*map(str,args)],stdout=sys.stdout,stderr=sys.stderr,creationflags=subprocess.CREATE_NO_WINDOW)
 def trigger(self,name):
  self.profile[name+'_request']=self.elapsed()
  (self.stage/(name+'.go')).touch()
  limit=time.monotonic()+1200
  while not (self.stage/(name+'.ready')).exists():
   if self.jobs[name].poll() is not None:
    self.wait(name);break
   if time.monotonic()>limit:raise TimeoutError(name)
   time.sleep(.01)
  self.profile[name+'_ready']=self.elapsed()
 def wait(self,name):
  p=self.jobs[name]
  if p.wait(timeout=1200)!=0:raise RuntimeError('111 worker failed: '+name)
  self.profile[name+'_done']=self.elapsed()
 def close(self):
  (self.stage/'stop').touch()
  for p in self.jobs.values():
   if p.poll() is not None:continue
   try:p.wait(timeout=4)
   except subprocess.TimeoutExpired:
    p.terminate();p.wait(timeout=30)
def single(file,plan):
 import names_overlap
 file=Path(file)
 print('独立版 | 111 锁名并行预载；不跳过姓名识别。',flush=True)
 with tempfile.TemporaryDirectory(dir=E/'work',prefix='session-') as tmp:
  path=Path(tmp);stage=path/'post';stage.mkdir()
  r=Runner(stage)
  save(path/'plan.json',plan)
  save(stage/'source.json',dict(audio=str(file)))
  try:
   r.launch('direct',run.py,E/'app/direct147.py',path,'--cuda',file)
   r.launch('ja',run.py,E/'scripts/prefetch_ja.py',stage,'--cuda')
   r.launch('ner',sys.executable,E/'scripts/prefetch_ner.py',stage/'blind.json',stage/'ner.json','--cuda')
   batch=path/'batch.json'
   while not batch.exists() and r.jobs['direct'].poll() is None:time.sleep(.035)
   if not batch.exists():r.wait('direct')
   for _ in range(300):
    try:dest=Path(load(batch)['folder']);break
    except (OSError,ValueError):time.sleep(.02)
   else:raise RuntimeError('missing batch')
   r.profile['raw']=r.elapsed()
   from jobs147 import progress
   progress(plan,"统一姓名并写入字幕",.96,1,plan["warm"])
   names_overlap.main(path,'--cuda',r)
   r.profile['final']=r.elapsed()
   r.wait('direct')
   for child in ('ner','ja'):
    if (stage/(child+'.go')).exists():r.wait(child)
   for name in ('ja','ner'):
    f=stage/(name+'.timing')
    if f.is_file():r.profile[name]=load(f)
   save(dest/'111'/'timings.json',r.profile)
   print('TIMINGS',r.profile,flush=True)
  finally:r.close()
