"""Small prefix probes select routes for PUBLIC, pinned artifacts only."""
from pathlib import Path
from urllib import parse,request
import http.client,concurrent.futures as cf,hashlib,json,time,threading,sys,os
BASE=Path(__file__).resolve().parents[1]
GROUPS={
 'PyPI':['https://files.pythonhosted.org','https://pypi.tuna.tsinghua.edu.cn','https://mirrors.aliyun.com/pypi'],
 'Torch':['https://download-r2.pytorch.org/whl','https://download.pytorch.org/whl','https://mirrors.nju.edu.cn/pytorch/whl','https://mirrors.aliyun.com/pytorch-wheels'],
 'HF':['https://huggingface.co','https://hf-mirror.com']}
hosts={parse.urlsplit(x).hostname for li in GROUPS.values()for x in li}
def safe(url):
    u=parse.urlsplit(url)
    h=u.hostname or ''
    return u.scheme=='https' and u.port in (443,None) and not u.username and not u.password and (h in hosts or h.endswith(('.hf.co','.huggingface.co','.hf-mirror.com')))
class Bound(request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,hdrs,new):
        if not safe(new):raise ValueError('镜像跳转到未批准域名')
        return super().redirect_request(req,fp,code,msg,hdrs,new)
def openurl(url,size=0,timeout=40):
    if not safe(url):raise ValueError('无效下载源')
    headers={'User-Agent':'Faster-Whisper-ASMR-Studio/0.1.0-rc.2','Accept-Encoding':'identity'}
    if size:headers['Range']='bytes=0-%d'%(size-1)
    res=request.build_opener(Bound()).open(request.Request(url,headers=headers),timeout=timeout)
    if not safe(res.url) or res.status not in ((200,206) if size else (200,)):
        res.close();raise ValueError('下载源响应异常')
    return res
def probe(group,prefix):
    row=PROBES[group]
    start=time.monotonic()
    try:
        with openurl(prefix+'/'+row['path'],65536,8)as r:
            buf=r.read(65536)
            dst=parse.urlsplit(r.url).hostname
        if hashlib.sha256(buf).hexdigest()!=row['pin']:raise ValueError('前缀校验失败')
        dt=max(.001,time.monotonic()-start)
        return dt,('%d ms · %.0f KiB/s%s'%(dt*1000,len(buf)/1024/dt,' → '+dst if dst!=parse.urlsplit(prefix).hostname else ''))
    except Exception as e:return float('inf'),'不可用（'+type(e).__name__+'）'
PROBES=json.loads((BASE/'tools/probes.json').read_bytes())
cache={};locks={k:threading.Lock()for k in GROUPS}
def log(s):print('网络｜'+s,file=sys.stderr if '--json' in sys.argv else sys.stdout,flush=True)
def routes(key):
    group='Torch' if key in ('TorchCPU','TorchGPU')else key
    with locks[group]:
        if key not in cache:
            urls=GROUPS[group]
            with cf.ThreadPoolExecutor(max_workers=len(urls))as pool:
                jobs=[pool.submit(probe,key,src)for src in urls]
                scores=[j.result()for j in jobs]
            for u,(_,msg)in zip(urls,scores):log(key+' · '+parse.urlsplit(u).hostname+'  '+msg)
            available=[i for i in range(len(urls)) if scores[i][0]!=float('inf')]
            order=sorted(range(len(urls)),key=lambda i:scores[i][0])
            if available:
                # Small differences favour the publisher. Never use a broken route first.
                if 0 in available and scores[0][0]<=scores[order[0]][0]*1.25:
                    order.remove(0);order.insert(0,0)
                log(key+' 选用 '+parse.urlsplit(urls[order[0]]).hostname)
            else:log(key+' 测速均未通过，尝试正常请求；请检查代理或准备离线缓存')
            cache[key]=[urls[i] for i in order]
        return list(cache[key])
# One meter per phase, across concurrent downloads. Counters reset on retries.
from collections import deque
class Transfer:
    def __init__(self,title,items):
        self.title=title; self.sizes=dict(items); self.total=sum(self.sizes.values())
        self.pos={}; self.received=0;self.mu=threading.Lock();self.last=0
        self.hist=deque([(time.monotonic(),0)])
    def update(self,key,n,delta,force=False):
        with self.mu:
            now=time.monotonic();self.received+=delta;self.pos[key]=n
            if not force and now-self.last<.45:return
            self.last=now;self.hist.append((now,self.received))
            while len(self.hist)>2 and self.hist[1][0]<now-5:self.hist.popleft()
            dt=now-self.hist[0][0]
            speed=int((self.received-self.hist[0][1])/dt) if dt>=.35 else 0
            log('@@NET161|%s|%d|%d|%d'%(self.title,sum(self.pos.values()),self.total,speed))
meter=None
def start_phase(title,items):
    global meter
    meter=Transfer(title,items)
def sample(src,path):
    # Measure the actual artifact, not just a fast landing page.
    started=time.monotonic()
    try:
        with openurl(src+'/'+path,524288,5)as r:
            b=r.read(524288)
        return len(b)/max(.05,time.monotonic()-started) if len(b)==524288 else 0
    except (OSError,ValueError,http.client.HTTPException):return 0
def fetch(key,path,size,pin,tmp,show=log):
    if not path or path.startswith('/') or '..'in path or '://'in path or '?'in path:raise ValueError('仅允许锁定的公共文件')
    q=routes(key);group='Torch' if key in ('TorchCPU','TorchGPU')else key
    progress=meter if meter and pin in meter.sizes else Transfer(key,[(pin,size)])
    switched=False;attempts=len(q)+1
    while q and attempts:
        attempts-=1;src=q.pop(0);domain=parse.urlsplit(src).hostname
        probe=None;executor=None;reselect=False
        try:
            tmp.unlink(missing_ok=True)
            n=0;h=hashlib.sha256();progress.update(pin,0,0)
            with openurl(src+'/'+path,timeout=25)as r,tmp.open('xb')as out:
                stamp=time.monotonic();anchor=0
                while b:=r.read(131072):
                    n+=len(b)
                    if n>size:raise ValueError('大小异常')
                    h.update(b);out.write(b);progress.update(pin,n,len(b))
                    now=time.monotonic();elapsed=now-stamp
                    if q and not switched and size-n>8388608 and elapsed>=8:
                        rate=(n-anchor)/elapsed
                        if rate<1048576 and probe is None:
                            executor=cf.ThreadPoolExecutor(max_workers=min(3,len(q)))
                            probe={u:executor.submit(sample,u,path)for u in q}
                            log(key+' 速度持续偏低，边下载边检测其他来源')
                        if probe and (all(f.done() for f in probe.values()) or elapsed>=15):
                            best,alt=max((f.result() if f.done() else 0,u) for u,f in probe.items())
                            if best>rate*1.6 and size/best+3 < .85*(size-n)/max(1,rate):
                                log(key+' 慢速切源 '+domain+' → '+parse.urlsplit(alt).hostname+'，重新下载并验证完整文件')
                                q.remove(alt);q.insert(0,alt);q.append(src)
                                with locks[group]:
                                    cache[key]=[alt]+[v for v in cache[key]if v!=alt]
                                switched=True;reselect=True;break
                            probe=None;executor.shutdown(wait=False);executor=None
                            stamp=now;anchor=n
                        elif not probe:stamp=now;anchor=n
                if reselect:continue
                out.flush();os.fsync(out.fileno())
            if n!=size or h.hexdigest()!=pin:raise ValueError('内容校验不符')
            progress.update(pin,n,0,True)
            return
        except (OSError,ValueError,TimeoutError,ConnectionError,http.client.HTTPException)as e:
            tmp.unlink(missing_ok=True)
            with locks[group]:
                rank=cache[key]
                if rank and rank[0]==src:cache[key]=rank[1:]+[src]
            log(key+' · '+domain+' 下载失败或校验不符，切换来源 ('+type(e).__name__+')')
        finally:
            if executor:executor.shutdown(wait=False)
    raise ValueError(key+' 所有固定来源均未通过校验，请检查网络/代理，或使用离线缓存。')
def diagnostic():
    log('64 KiB 首段测速，含 TLS 时间，非持续带宽。代理设置：'+('可检测到'if request.getproxies().get('https')else '未检测到显式 HTTPS 代理'))
    with cf.ThreadPoolExecutor(max_workers=3)as pool:
        list(pool.map(routes,('PyPI','TorchCPU','TorchGPU','HF')))
if __name__=='__main__':diagnostic()
