"""Offline Windows auto-dispatch. Keep the pinned inference engine untouched."""
from pathlib import Path
import argparse,ctypes,hashlib,json,os,re,shutil,subprocess,sys,time

HOME=Path(__file__).resolve().parents[1]
MIB=1024**2
TYPES={'.wav','.mp3','.flac','.m4a','.ogg','.opus','.mp4','.mkv','.mov','.webm','.avi','.m4v','.ts','.m2ts','.flv','.wmv','.mpg','.mpeg'}
OPTIONS={'high':'--gpu-high','low':'--gpu-low','cpu':'--cpu'}
LABELS={'high':'GPU 高显存 · 单轨并行预载','low':'GPU 低显存 · 串行','cpu':'CPU 多线程'}
class NotReady(Exception):pass

def read(p):
    return json.loads(p.read_bytes())

def audio_files(raw):
    # Never glob the incoming argument or expand its environment variables.
    result=[];seen=set()
    for value in raw:
        p=Path(value).resolve(strict=True)
        if p.is_dir():
            paths=sorted((v for v in p.iterdir() if v.is_file() and v.suffix.lower() in TYPES),
                         key=lambda v:([int(z) if z.isascii() and z.isdigit() else z.casefold() for z in re.split(r'([0-9]+)',v.name)],v.name))
            if not paths:raise NotReady('文件夹顶层没有支持的音视频：'+str(p))
        else:paths=[p]
        for v in paths:
            f=v.resolve(strict=True)
            if not f.is_file() or f.suffix.lower() not in TYPES or not f.stat().st_size:
                raise NotReady('不支持或为空的音视频：'+str(f))
            if f not in seen:
                seen.add(f);result.append(str(f))
    return result

def device(free,count,largest,ready,why='',explicit='auto',parallel=True):
    """Only device selection changes. Never silently reduce model precision."""
    if explicit=='cpu':return 'cpu','手动指定 CPU'
    if not ready or free is None or free<5120:
        reason=why or '无法可靠读取可用显存'
        if free is not None and free<5120:reason='可用显存低于 5 GiB 保守线'
        if explicit in ('high','low'):raise NotReady('无法使用指定的 GPU：'+reason)
        return 'cpu',reason
    if explicit=='low':return 'low','手动指定串行'
    if count>1:return 'low','批量音轨按顺序运行，不并行加载'
    if largest>180*MIB:return 'low','音频超过 180 MiB'
    if free<10240:return 'low','可用显存不足 10 GiB'
    if not parallel:return 'low','当前设备映射不适合并行预载'
    return 'high','单轨不超过 180 MiB，可用显存至少 10 GiB，启动时复核'

def memory():
    class Mem(ctypes.Structure):
        _fields_=[('length',ctypes.c_uint32),('load',ctypes.c_uint32)]+[(k,ctypes.c_uint64)for k in 'abcdefg']
    x=Mem();x.length=ctypes.sizeof(x)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(x)):
        raise NotReady('无法取得系统可用内存，请稍后重试。')
    return x.a//MIB,x.b//MIB

def invoke(python,kind,ort,vad,full):
    cmd=[str(python),'-I','-B','-X','utf8',str(HOME/'scripts/device_probe.py'),kind,str(ort),str(vad)]
    if full:cmd.append('--full')
    env=dict(os.environ,HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    if kind=='cpu':env['CUDA_VISIBLE_DEVICES']='-1'
    try:
        v=subprocess.run(cmd,capture_output=True,stdin=subprocess.DEVNULL,timeout=60,env=env,
                         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),shell=False)
        for z in reversed(v.stdout.decode('utf8','replace').splitlines()):
            if z.startswith('RESULT:') and not v.returncode:return json.loads(z[7:])
        return dict(reason='组件探测退出码 '+str(v.returncode))
    except subprocess.TimeoutExpired:return dict(reason='组件探测超时')
    except OSError as exc:return dict(reason=str(exc))

def check_layout():
    root=HOME
    cfg=read(root/'portable146.json')
    if not cfg.get('portable') or cfg.get('format')!=1:
        raise NotReady('独立版清单不匹配，请恢复完整文件夹。')
    def local(name):
        dest=(root/name).resolve()
        if not dest.is_relative_to(root) or Path(name).is_absolute():
            raise NotReady('拒绝读取目录以外的配置路径。')
        return dest
    for name,expected in cfg['small'].items():
        p=local(name)
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:
            raise NotReady('文件缺失或已改变：'+name+'。请恢复同版文件。')
    for name,size in cfg['large'].items():
        p=local(name)
        if not p.is_file() or p.stat().st_size!=size:
            raise NotReady('运行库或模型不完整：'+name)
    for tag in ('engine','ort','out'):
        local(cfg[tag])
    if not Path(sys.executable).is_relative_to(root/'runtime'):
        raise NotReady('请从独立版 EXE 启动。')
    entry=local(cfg['entry'])
    asr=Path(sys.executable)
    free=shutil.disk_usage(root).free//MIB
    if free<512:raise NotReady('输出磁盘空间不足，请至少保留 512 MiB。')
    return cfg,root,entry,asr,free

def inspect(files,requested='auto',full=False,limit=None):
    precision,thread_count=cpu_settings(requested,limit)
    if requested=='cpu-int8':requested='cpu'
    started=time.monotonic()
    cfg,root,entry,asr,disk=check_layout()
    ram,avail=memory()
    if avail<4096:raise NotReady('当前可用内存不足 4 GiB，请释放内存再试。')
    ort=root/cfg['ort'];vad=root/cfg['engine']/'models/whisper_vad.onnx'
    if requested=='cpu':os.environ['CUDA_VISIBLE_DEVICES']='-1'
    from concurrent.futures import ThreadPoolExecutor
    # No inference is dispatched until both real device probes and all checks pass.
    with ThreadPoolExecutor(max_workers=2) as pool:
        if requested!='cpu' and (root/'runtime/ort-gpu/onnxruntime').is_dir():
            early=pool.submit(invoke,asr,'gpu',ort,vad,full)
        else:early=None
        if requested=='cpu' or full:early_cpu=pool.submit(invoke,asr,'cpu',ort,vad,full)
        else:early_cpu=None
        front=invoke(sys.executable,'front',ort,vad,full)
    if not front.get('cpu'):raise NotReady('主环境检查未通过：'+front.get('reason','缺少运行组件'))
    free=front.get('free')
    gpu={'ok':False,'reason':front.get('reason','未检测到可用的 NVIDIA CUDA 设备')}
    if requested!='cpu' and front.get('cuda') and free is not None and free>=5120:
        gpu=early.result() if early else invoke(asr,'gpu',ort,vad,full)
    n=len(files)
    largest=max((Path(x).stat().st_size for x in files),default=0)
    parallel=os.environ.get('CUDA_VISIBLE_DEVICES','0').strip()=='0' and bool(shutil.which('nvidia-smi'))
    mode,reason=device(free,n,largest,gpu.get('ok',False),gpu.get('reason',''),requested,parallel)
    cpu=early_cpu.result() if early_cpu else invoke(asr,'cpu',ort,vad,full) if mode=='cpu' else None
    if mode=='cpu':
        if not cpu.get('ok'):raise NotReady('纯 CPU 环境不可用：'+cpu.get('reason','未检测到 FP32'))
        if precision not in cpu.get('types',[]):
            raise NotReady('当前处理器或推理库不支持 '+precision+'，请使用标准 FP32。')
        if avail<8192:raise NotReady('CPU 主译需更多内存，建议至少释放到 8 GiB 可用。')
    return dict(version=cfg['version'],mode=mode,reason=reason,files=n,
                cpu_precision=precision if mode=='cpu' else None,
                cpu_threads=thread_count if mode=='cpu' else None,
                int8_opt_in=mode=='cpu' and precision=='int8_float32',
                largest_mib=round(largest/MIB,2),
                gpu_name=front.get('name'),gpu_free_mib=free,gpu_total_mib=front.get('total'),gpu=gpu,cpu=cpu,
                ram_mib=ram,available_ram_mib=avail,disk_free_mib=disk,threads=os.cpu_count(),
                seconds=round(time.monotonic()-started,2)),entry,root/cfg['out']

def cpu_settings(requested,limit=None):
    available=(getattr(os,'process_cpu_count',os.cpu_count)() or os.cpu_count() or 1)
    n=min(8,available)
    if limit is not None:
        if not 1<=limit<=n:
            raise NotReady('CPU 线程数必须在 1 到 %d 之间。'%n)
        n=limit
    return ('int8_float32' if requested=='cpu-int8' else 'float32'),n

def options(argv):
    p=argparse.ArgumentParser(description='Faster-Whisper-ASMR-Studio | 自动选择本机设备。一次仅选择同一作品。')
    devices=p.add_mutually_exclusive_group()
    for name,flag in OPTIONS.items():devices.add_argument(flag,dest='profile',action='store_const',const=name)
    devices.add_argument('--cpu-int8',dest='profile',action='store_const',const='cpu-int8',help='仅本次强制 CPU INT8 快速模式，译文可能变化')
    p.add_argument('--cpu-threads',type=int,choices=range(1,9),metavar='1..8',help='使用 CPU 时的主译线程数，默认最多 8')
    devices.add_argument('--auto',dest='profile',action='store_const',const='auto')
    devices.add_argument('--cuda',dest='profile',action='store_const',const='high')
    p.set_defaults(profile='auto')
    p.add_argument('--names',choices=('off','auto','on'),default='auto',help='可选姓名：缺少时自动跳过，on 强制核验')
    p.add_argument('--check',action='store_true',help='只检测运行环境，不翻译')
    p.add_argument('--json',action='store_true',help='仅输出检测 JSON，不翻译')
    actions=p.add_mutually_exclusive_group()
    for name,helptext in [('setup','初始化并补齐允许下载的缺失文件'),('resume','恢复上一次选择'),('pause','请求安全暂停'),('status','显示当前进度')]:
        actions.add_argument('--'+name,action='store_true',help=helptext)
    p.add_argument('--force',action='store_true',help='忽略缓存并重新翻译')
    p.add_argument('--offline',action='store_true',help='仅校验，不联网')
    p.add_argument('--pause-after',type=int,default=0,help='完成指定数量的新音轨后暂停')
    p.add_argument('files',nargs='*')
    opts=p.parse_args(argv)
    if opts.cpu_threads is not None and opts.profile not in ('cpu','cpu-int8'):
        p.error('指定线程数请同时使用 --cpu 或 --cpu-int8')
    return opts

def choose(argv):
    opts=options(argv)
    files=audio_files(opts.files)
    info,_,_=inspect(files,opts.profile,limit=opts.cpu_threads)
    profile=info['mode']
    return profile,'--cpu'if profile=='cpu'else '--cuda',False,files

def explain(info):
    print('内存：可用 %.1f / %.1f GiB   |   磁盘可用 %.1f GiB   |   CPU %s 线程'%(
        info['available_ram_mib']/1024,info['ram_mib']/1024,info['disk_free_mib']/1024,info['threads']))
    if info['gpu_name']:
        print('显卡：%s   |   当前可用 %d / %d MiB'%(info['gpu_name'],info['gpu_free_mib'],info['gpu_total_mib']))
    for k in ('gpu','cpu'):
        d=info[k]
        if d:print(k.upper()+' 检测：'+('通过 · '+d['provider'] if d.get('ok')else d.get('reason','不可用')))
    print('运行方式：'+LABELS[info['mode']]+'   |   '+info['reason'])
    if info['mode']=='cpu':
        print('CPU 主译：%s · %d 线程 · 指令集自动'%('INT8 快速（可选）' if info['int8_opt_in'] else 'FP32 标准（默认）',info['cpu_threads']))
        if info['int8_opt_in']:print('提示：INT8 可能增加错译或漏译，重要内容建议用 FP32。')
    if not info['files']:print('未指定音频，以上为单个小文件预估。批量或大文件将采用串行路径。')
    else:print('音频数量：%d   |   最大 %.1f MiB'%(info['files'],info['largest_mib']))
    print('检测耗时 %.2f 秒'%info['seconds'],flush=True)

def main():
    opts=options(sys.argv[1:])
    if opts.pause_after<0:raise SystemExit('暂停轨数不能为负')
    sys.path.insert(0,str(HOME/'scripts'))
    import boot146 as boot
    for path,expected in {'app/direct147.py': '572950c8dd05fa35cf82eb10f8e461cf005e03fe2a8fc657111602c4005d5b06', 'scripts/jobs147.py': '0f4419a0d1861c7e663d12b5dde1141dfcc89bf1a103c09622ddc99b9ecead2e', 'scripts/pipeline147.py': 'bca6c40c4efb590181b0cb7904c894bde083c09099c75480dc02ff3e9930dd11', 'scripts/boot146.py': '50bb3bfa9696da719a00de03d5983166d978cd8826b2d5a1d324579847bd674c'}.items():
        if boot.sha(HOME/path)!=expected:raise SystemExit('实时字幕组件校验失败：'+path)
    from jobs147 import run, get_json, note_stop, latest_progress
    import msvcrt,contextlib
    def say(s):
        if not opts.json:print(s,flush=True)
    state=HOME/'work/146'
    started=False
    try:
        if opts.status or opts.pause:
            data=latest_progress()
            if not data:raise ValueError('暂无 146 任务记录。')
            if opts.pause:
                if data['stage'] not in ('翻译中','准备模型','已存检查点'):raise ValueError('当前没有可暂停的主译阶段。')
                try:
                    with boot.single(state):raise ValueError('任务已停止，可直接继续上次任务。')
                except ValueError as exc:
                    if '另一个' not in str(exc):raise
                boot.inside(state,'PAUSE').touch()
                print('暂停请求已提交。将在安全边界停下，已完成的整轨保留。')
                return 0
            print(json.dumps(data,ensure_ascii=False,indent=None if opts.json else 2))
            return 0
        if opts.resume and (opts.files or opts.profile!='auto' or opts.cpu_threads or opts.force):
            raise ValueError('继续上次任务时不要提供新文件、精度或强制重译选项。')
        if opts.setup and (opts.files or opts.force or opts.pause_after):raise ValueError('初始化时不处理音频。')
        passive=(opts.check or opts.json) and not opts.setup
        if not opts.files and not (opts.resume or opts.setup or passive):
            raise ValueError('请双击自动运行、拖入文件或使用 --resume。')
        state=boot.configure(HOME)
        with boot.single(state):
            if opts.resume:
                last=get_json(state/'last.json')
                if not last:raise ValueError('还没有可恢复的任务，请先选音轨。')
                opts.profile=last['profile'];opts.cpu_threads=last['threads']
                opts.files=last['files']
                opts.names=last.get('names','off')
                if opts.profile not in ('cpu-int8','high','low','cpu','auto') or not opts.files:raise ValueError('上次任务记录异常。')
                if not all(isinstance(x,str)and Path(x).is_file() for x in opts.files):raise ValueError('部分音频已移动，请重新拖入。')
                say('继续上次选择，复核音频内容与原设置：'+opts.profile)
            files=audio_files(opts.files)
            cfg_hash=boot.sha(HOME/'portable146.json')
            if cfg_hash!='14921e7ea955e8f0f91e5138f1c5d04ee3e4bfb3fd9755c7aaffb918281cc6e1':raise ValueError('146 运行清单异常，请恢复原文件。')
            first=(get_json(state/'environment.json') or {}).get('revision')!=cfg_hash
            say('首次配置：初始化本地环境、校验模型…' if first else '正在校验本地模型及运行环境…')
            if not passive and not opts.offline:say('按实际网速选择官方或镜像源；P75 只从用户指定位置获取。')
            active,enhanced,names=boot.select_profile(HOME,opts.names)
            say('主译模型：'+'P75 · 135'+' · 姓名识别：'+('开启' if names else '关闭'))
            if opts.names=='auto' and not names:say('可选姓名组件不完整，自动跳过，不影响基础翻译。')
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=1) as pool:
                existing=not (first or passive or opts.setup) and all((HOME/k).is_file()for k in active)
                pending=pool.submit(inspect,files,opts.profile,False,opts.cpu_threads) if existing and opts.offline else None
                models=boot.verify(HOME,not opts.offline and not passive,emit=say,only=active,only_check=passive)
                info,entry,output=pending.result() if pending else inspect(files,opts.profile,first or opts.setup or passive,opts.cpu_threads)
            info.update(names=names,enhanced=enhanced)
            if not names and info['mode']=='high':
                info['mode']='low';info['reason']='姓名识别关闭，使用单模型 GPU 串行直译' 
            if not passive:
                boot.atomic(state/'environment.json',dict(revision=cfg_hash,ready=True,python=sys.version.split()[0],
                    device=info['mode'],gpu=info['gpu_name'],threads=info['threads'],last_verified=time.time(),models=models['verified']))
            if opts.json:
                print(json.dumps(dict(ok=True,action='setup'if opts.setup else 'check',models=models,first_run=first,**info),ensure_ascii=False))
                return 0
            explain(info)
            say('模型校验通过：%d 个文件；本次修复 %d 个。'%(models['verified'],len(models['repaired'])))
            if opts.setup or passive:
                say('运行环境和所选模型已就绪。'if opts.setup else '只检测，未下载或翻译。')
                return 0
            if not files:raise ValueError('没有音轨')
            boot.inside(state,'PAUSE').unlink(missing_ok=True)
            started=True
            return run(files,info,dict(profile=opts.profile,threads=opts.cpu_threads,enhanced=enhanced,names='on' if names else 'off'),opts.force,opts.pause_after)
    except KeyboardInterrupt:
        if started:note_stop('中断待恢复')
        print('已中断，之前完成的音轨已保存。请使用继续上次任务。',file=sys.stderr)
        return 130
    except (OSError,KeyError,TypeError,ValueError,NotReady,RuntimeError,subprocess.CalledProcessError) as exc:
        if started:note_stop('中断待恢复')
        if opts.json:print(json.dumps(dict(ok=False,error=str(exc)),ensure_ascii=False))
        else:print('无法完成：'+str(exc),file=sys.stderr)
        return 2

if __name__=='__main__':raise SystemExit(main())
