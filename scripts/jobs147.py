"""Versioned track checkpoints. No audio is copied. All text remains local."""
from pathlib import Path
import os,sys,hashlib,json,time,datetime,tempfile,subprocess,contextlib
from boot146 import ROOT,read,sha,inside,atomic
STATE=ROOT/'work/146'
def fingerprint(value):
    data=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    return hashlib.sha256(data.encode('utf8')).hexdigest()

def get_json(path):
    try:return read(path)
    except (OSError,ValueError):return None

# Display snapshots are best effort. Job/cache/subtitle commits still use strict atomic().
_last_snapshot=None
_disk_key=None
_disk_at=0.
_retry_at=0.
_warned=set()
def latest_progress():
    options=[get_json(STATE/name) for name in ('progress.json','progress.aux.json')]
    options.append(_last_snapshot)
    return max((d for d in options if isinstance(d,dict) and d.get('stage') and
                type(d.get('stamp_ns',0)) is int),key=lambda d:d.get('stamp_ns',0),default=None)

def _post(v):
    global _last_snapshot,_disk_key,_disk_at,_retry_at
    v['stamp_ns']=time.time_ns()
    _last_snapshot=v
    token=os.environ.get('STUDIO_STATUS_ID')
    if token:
        print('\n@@HC147@@'+json.dumps(dict(kind='progress',session=token,status=v),
              ensure_ascii=True,separators=(',',':')),flush=True)
    now=time.monotonic()
    key=(v.get('job'),v['stage'],v.get('track'))
    ordinary=v['stage']=='翻译中'
    if ordinary and key==_disk_key and now-_disk_at<2.0:return
    _disk_key,_disk_at=key,now
    if not ordinary or now>=_retry_at:
        for delay in (0,.02,.05,.10):
            if delay:time.sleep(delay)
            try:
                atomic(STATE/'progress.json',v)
                _retry_at=0.
                return
            except OSError as exc:
                if exc.errno not in (1,13,16) and getattr(exc,'winerror',None) not in (5,32,33):break
        _retry_at=time.monotonic()+10.
        if 'main' not in _warned:
            print('提示：主进度文件暂不可写，改用备用进度；不影响翻译。',flush=True)
            _warned.add('main')
    try:
        atomic(STATE/'progress.aux.json',v)
    except OSError:
        if 'aux' not in _warned:
            print('提示：进度暂时只在内存显示，磁盘状态可能滞后。',flush=True)
            _warned.add('aux')

def progress(plan,phase,ratio,n,eta=None,track=0,**kw):
    ratio=max(0.,min(1.,float(ratio)))
    val=dict(job=plan['job'],stage=phase,completed=n,total=len(plan['items']),track=track,
             percent=round(100*ratio,1),eta_seconds=None if eta is None else max(0,round(eta)),
             updated=datetime.datetime.now().isoformat(timespec='seconds'),**kw)
    _post(val)
    seconds=val['eta_seconds']
    est='估算中' if seconds is None else ('%02d:%02d:%02d'%(seconds//3600,seconds//60%60,seconds%60))
    print(f"[{val['percent']:5.1f}%] {phase} | 已译 {n}/{val['total']}"+(f" | 当前第 {track} 轨"if track else '')+' | 预计剩余 '+est,flush=True)
def note_stop(phase):
    z=latest_progress()
    if isinstance(z,dict) and z.get('stage') not in ('完成','已跳过'):
        z.update(stage=phase,eta_seconds=None,updated=datetime.datetime.now().isoformat(timespec='seconds'))
        _post(z)
VIDEO=frozenset({'.mp4','.mkv','.mov','.webm','.avi','.m4v','.ts','.m2ts','.flv','.wmv','.mpg','.mpeg'})
def video(path):
    return Path(path).suffix.lower() in VIDEO

def formats_for(path):
    return ('srt',) if video(path) else ('srt','lrc')

def start_ms(path):
    # PyAV/faster-whisper decodes audio stream zero from sample zero. Restore its
    # position on the presentation timeline only AFTER acoustic/name processing.
    if not video(path):return 0
    import av
    with av.open(str(path)) as container:
        if not container.streams.audio:raise ValueError('视频没有音轨：'+Path(path).name)
        first=next(container.decode(audio=0),None)
        if first is None:raise ValueError('音轨无法解码：'+Path(path).name)
        if first.pts is None or first.time_base is None:return 0
        origin=(container.start_time or 0)/av.time_base
        return round((float(first.pts*first.time_base)-origin)*1000)

def on_screen(seq,offset):
    if not offset:return seq
    return [s._replace(start=max(0,s.start+offset),end=s.end+offset) for s in seq if s.end+offset>0]

def preview_rows(rows,offset):
    if not offset:return rows
    return [dict(s,start=max(0,s['start']+offset),end=s['end']+offset) for s in rows if s['end']+offset>0]

def beside(source,data):
    # Publish a complete file only. A conflict or a simultaneous writer never
    # replaces an existing subtitle. Windows rename refuses existing targets.
    source=Path(source)
    if not data.strip():return None
    with tempfile.NamedTemporaryFile(dir=source.parent,prefix='.studio-',suffix='.tmp',delete=False) as out:
        tmp=Path(out.name)
        try:out.write(data)
        except OSError:
            out.close();tmp.unlink(missing_ok=True);raise
    try:
        for n in range(1000):
            ext='.srt' if not n else '.zh.srt' if n==1 else '.zh.'+str(n)+'.srt'
            dest=source.with_suffix(ext)
            try:
                if os.name=='nt':tmp.rename(dest)
                else:os.link(tmp,dest)
                return dest
            except FileExistsError:
                if not dest.is_symlink() and dest.is_file() and dest.stat().st_size==len(data) and dest.read_bytes()==data:return dest
        raise FileExistsError('同名字幕冲突过多')
    finally:tmp.unlink(missing_ok=True)

def sidecars(plan,loc):
    for it in plan['items']:
        source=Path(it['path'])
        if not video(source):continue
        result=loc/('%03d'%it['number'])/(source.stem+'.srt')
        try:
            dest=beside(source,result.read_bytes())
            if dest:print('视频外挂字幕：',dest,flush=True)
            else:print('未检测到对白，不生成空外挂字幕：',source.name,flush=True)
        except OSError as exc:
            print('无法写入视频旁，字幕已保留在输出目录：',result,str(exc),flush=True)

def input_info(f):
    import av
    with av.open(str(f)) as a:
        stream=next((s for s in a.streams if s.type=='audio'),None)
        if stream is None:raise ValueError('找不到音频流：'+f.name)
        duration=float(stream.duration*stream.time_base) if stream.duration and stream.time_base else (a.duration or 0)/1e6
    if duration<=0:raise ValueError('无法取得音频时长：'+f.name)
    return round(duration,3)

def cache_path(it):return inside(STATE,'cache/'+it['key']+'.json')
def cached(it):
    data=get_json(cache_path(it))
    try:
        if data['key']!=it['key'] or data['sha']!=fingerprint(data['packet']):return None
        p=data['packet']
        if not isinstance(p['rows'],list) or not isinstance(p['speech'],list):return None
        return p
    except (KeyError,TypeError,ValueError):return None

def packet(plan,session):
    target=Path(plan['folder']);items=[]
    for it in plan['items']:
        p=cached(it)
        if p is None or sha(Path(it['path']))!=it['sha']:raise ValueError('音频或检查点已改变，请重新提交同一批音频。')
        prefix=target/('%03d'%it['number'])/Path(it['path']).stem
        items.append(dict(path=it['path'],prefix=str(prefix),speech=p['speech'],rows=p['rows']))
    atomic(session/'batch.json',dict(folder=str(target),audio=items))

def final_files(plan,folder):
    root=inside(ROOT/'translations',folder)
    if root.parent!=ROOT/'translations':raise ValueError('输出目录非法')
    z={}
    for item in plan['items']:
        for kind in formats_for(item['path']):
            ext='.'+kind
            key='111/%03d/%s%s'%(item['number'],Path(item['path']).stem,ext)
            p=inside(root,key)
            z[key]=sha(p)
    z['111/111.json']=sha(inside(root,'111/111.json'))
    if read(root/'111/111.json')['tracks']!=len(plan['items']):raise ValueError('轨数不一致')
    return z

def plain_export(plan,session):
    # Assemble from validated records, also when cached tracks have no raw files here.
    from api097 import api,Segment
    writer=api(ROOT/'app/support.py').SubWriter
    target=Path(plan['folder'])
    if target.resolve().parent!=ROOT/'translations':raise ValueError('output scope')
    temp=target/'.writing111';temp.mkdir()
    raw=read(session/'batch.json')['audio']
    if len(raw)!=len(plan['items']):raise ValueError('轨道数目不符')
    cues=0
    for item,data in zip(plan['items'],raw):
        if item['path']!=data['path']:raise ValueError('轨道顺序不符')
        d=temp/('%03d'%item['number']);d.mkdir()
        seq=[Segment(r['start'],r['end'],r['text'])for r in data['rows']]
        cues+=len(seq)
        seq=on_screen(seq,item['offset'])
        for ext in formats_for(item['path']):
            p=d/(Path(item['path']).stem+'.'+ext)
            getattr(writer,ext)(seq,str(p))
            if seq and not p.stat().st_size:raise ValueError('空字幕')
    atomic(temp/'111.json',dict(profile='P75_135',tracks=len(raw),cues=cues,changes=0,names_enabled=False))
    temp.rename(target/'111')
    print('姓名识别关闭，保留原始译文和时间戳。',flush=True)

def run(files,info,request,force=False,pause_after=0):
    if info['mode']=='cpu':os.environ['CUDA_VISIBLE_DEVICES']='-1'
    info_key=['cpu',info['cpu_precision'],info['cpu_threads']] if info['mode']=='cpu' else ['cuda','bfloat16']
    names=bool(info['names']);enhanced=bool(info['enhanced'])
    identity=fingerprint([sha(ROOT/'portable146.json'),info_key,enhanced,names])
    print('核对输入内容及既有字幕…',flush=True)
    items=[]
    for i,f in enumerate(files,1):
        path=Path(f);h=sha(path)
        # Include the canonical input path to avoid sharing across different works or identical audio names.
        k=fingerprint([identity,str(path),h])
        items.append(dict(number=i,path=str(path),sha=h,seconds=input_info(path),offset=start_ms(path),key=k))
    key=fingerprint([identity,[x['key']for x in items]])
    plan=dict(job=key,names=names,enhanced=enhanced,items=items,mode=info['mode'],total=sum(x['seconds'] for x in items),
              pause_after=pause_after,precision=info['cpu_precision'],threads=info['cpu_threads'])
    donepath=inside(STATE,'jobs/'+key+'.json')
    atomic(STATE/'last.json',dict(files=files,job=key,**request))
    done=get_json(donepath)
    if not force and isinstance(done,dict) and done.get('job')==key:
        try:
            if final_files(plan,done['folder'])==done['hashes']:
                loc=ROOT/'translations'/done['folder']/'111'
                sidecars(plan,loc)
                progress(plan,'已跳过',1,len(items),0,output=str(loc))
                print('全部音轨已有校验通过的字幕，跳过推理。原输出：',loc,flush=True)
                return 0
        except (ValueError,KeyError,TypeError,OSError):pass
    plan['pending']=[i for i,x in enumerate(items) if force or cached(x) is None]
    skipped=len(items)-len(plan['pending'])
    for i,item in enumerate(items):
        if i not in plan['pending']:
            packet147=cached(item)
            if packet147 is not None:
                print('\n@@HC147@@'+json.dumps(dict(kind='cached',track=item['number'],total=round(item['seconds']*1000),rows=preview_rows(packet147['rows'],item['offset'])),ensure_ascii=True),flush=True)
    plan['skipped']=skipped
    plan['prior']=sum(x['seconds']for j,x in enumerate(items)if j not in plan['pending'])
    plan['warm']=dict(high=9,low=15,cpu=18)[info['mode']]
    output=ROOT/'translations'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    output.mkdir(exist_ok=False);plan['folder']=str(output)
    progress(plan,'准备模型' if plan['pending']else '恢复字幕',.95*plan['prior']/plan['total'],skipped)
    if skipped:print(f'复用 {skipped} 轨主译，按原顺序统一做姓名处理；不会覆盖旧字幕。',flush=True)
    print('本次输出：',output/'111',flush=True)
    sys.path.insert(0,str(ROOT/'scripts'))
    import run as runtime
    mode='--cpu' if info['mode']=='cpu'else '--cuda'
    cpu_args=[info['cpu_precision'],str(info['cpu_threads'])]if mode=='--cpu'else []
    def serial():
        with tempfile.TemporaryDirectory(dir=ROOT/'work',prefix='session146-')as tmp:
            session=Path(tmp)
            atomic(session/'plan.json',plan)
            pending=[items[j]['path'] for j in plan['pending']]
            if pending:
                cmd=[str(runtime.py),'-I','-B','-X','utf8','-u',str(ROOT/'app/direct147.py'),tmp,mode,*cpu_args,*pending]
                if len(subprocess.list2cmdline(cmd).encode('utf-16-le'))//2>30000:raise ValueError('路径太长，请分批选择。')
                rc=subprocess.run(cmd,cwd=ROOT).returncode
                if rc==75:return 75
                if rc:raise RuntimeError('主译中断，已保留完成的音轨。')
            else:packet(plan,session)
            if not names:
                progress(plan,'写入字幕',.96,len(items),1)
                plain_export(plan,Path(tmp))
                return 0
            progress(plan,'统一姓名并写入字幕',.96,len(items),plan['warm'])
            subprocess.run([sys.executable,'-I','-B','-X','utf8','-u',str(ROOT/'scripts/names111.py'),tmp,mode],cwd=ROOT,check=True)
            return 0
    finished=False
    if names and info['mode']=='high' and len(items)==1 and plan['pending']:
        import pipeline147 as pipeline146
        if pipeline146.room(Path(files[0])):
            try:
                pipeline146.single(files[0],plan)
                finished=True
            except Exception as exc:
                if (latest_progress()or{}).get('stage')=='已暂停':
                    print('已暂停。使用继续上次任务恢复。');return 0
                print('并行阶段失败，转串行：',str(exc)[:200],flush=True)
                if cached(items[0]) is not None and not force:plan['pending']=[]
                output=ROOT/'translations'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                output.mkdir(exist_ok=False);plan['folder']=str(output)
    if not finished and serial()==75:
        print('已按要求暂停；再次拖入相同文件或使用“继续上次任务”即可。',flush=True)
        return 0
    for x in items:
        if sha(Path(x['path']))!=x['sha']:raise ValueError('原音频运行中发生变动，不标记完成。')
    vids=[('%03d'%it['number']) for it in items if video(it['path'])]
    if vids:
        meta=output/'111'/'111.json'
        atomic(meta,dict(read(meta),video_tracks=','.join(vids)))
    hashes=final_files(plan,output.name)
    sidecars(plan,output/'111')
    atomic(donepath,dict(job=key,folder=output.name,hashes=hashes))
    progress(plan,'完成',1,len(items),0,output=str(output/'111'))
    print('已校验并保存：',output/'111',flush=True)
    return 0

class Monitor:
    def __init__(self,session):
        self.session=session;self.plan=read(session/'plan.json')
        self.done=0.;self.elapsed=0.;self.count=0
    def begin(self,i,path):
        it=self.plan['items'][self.plan['pending'][i-1]]
        if Path(it['path'])!=path or sha(path)!=it['sha']:raise ValueError('输入发生变化，请重试。')
        self.it=it;self.t0=time.monotonic()
        self.update(0)
        return it['number']
    def update(self,fraction):
        if (STATE/'PAUSE').exists():
            (STATE/'PAUSE').unlink(missing_ok=True)
            note_stop('已暂停');raise SystemExit(75)
        plan=self.plan
        sec=self.done+self.it['seconds']*min(1.,max(0.,fraction))
        used=plan['prior']+sec;rest=max(0.,plan['total']-used)
        spent=self.elapsed+time.monotonic()-self.t0
        eta=rest*spent/sec+plan['warm'] if sec>0 else None
        progress(plan,'翻译中',.95*used/plan['total'],self.count+plan['skipped'],eta,self.it['number'])
    def commit(self,rec):
        it=self.it;p=self.plan
        if sha(Path(it['path']))!=it['sha']:raise RuntimeError('源文件变化，未保存此轨')
        data=dict(rows=rec['rows'],speech=rec['speech'])
        atomic(cache_path(it),dict(key=it['key'],sha=fingerprint(data),packet=data))
        self.done+=it['seconds'];self.count+=1;self.elapsed+=time.monotonic()-self.t0
        spent=p['prior']+self.done
        progress(p,'已存检查点',.95*spent/p['total'],p['skipped']+self.count,
                 (p['total']-spent)*self.elapsed/self.done+p['warm'],it['number'])
        if p['pause_after'] and self.count>=p['pause_after'] and self.count<len(p['pending']):
            note_stop('已暂停');raise SystemExit(75)
