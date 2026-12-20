"""Isolated Python environment builder. Only pinned binary wheels; no build hooks."""
from pathlib import Path,PurePosixPath
import sys,os,hashlib,json,urllib.request as ur,urllib.parse as up,zipfile,shutil,subprocess,tempfile,uuid,time,concurrent.futures as cf,threading
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import boot146 as boot
LOCK=ROOT/'tools/packages.lock.json'
import network153 as net
def note(msg):
    with mutex:print('配置｜'+msg,flush=True)
mutex=threading.Lock()
def get(item,cache,offline=False):
    target=boot.inside(cache,item['file'])
    if boot.matches(target,item):return target
    if offline:raise RuntimeError('离线缺少依赖缓存：'+item['name'])
    url=item['url']
    if item['name']=='torch':
        key='TorchCPU'if item['profile']=='cpu'else'TorchGPU'
        path=url.split('/whl/',1)[1]
    else:
        key='PyPI';path=url.split('/',3)[3]
    tmp=target.with_name('.wheel-'+uuid.uuid4().hex)
    try:
        net.fetch(key,path,item['bytes'],item['sha256'],tmp,note)
        os.replace(tmp,target)
        return target
    finally:tmp.unlink(missing_ok=True)
def acquire(items,folder,offline):
    folder.mkdir(parents=True,exist_ok=True)
    tasks=sorted((x for x in items if not boot.matches(boot.inside(folder,x['file']),x)),key=lambda i:-i['bytes'])
    net.start_phase('依赖下载',[(x['sha256'],x['bytes']) for x in tasks])
    if not tasks:note('依赖缓存已全部校验');return
    with cf.ThreadPoolExecutor(max_workers=5)as pool:
        futs={pool.submit(get,x,folder,offline):x for x in tasks}
        for i,f in enumerate(cf.as_completed(futs),1):
            f.result();note('依赖 %d/%d  %s 校验通过'%(i,len(tasks),futs[f]['name']))

def detect(request):
    if request=='cpu':return 'cpu'
    exe=Path(os.environ['SystemRoot'])/'System32/nvidia-smi.exe'
    ok=False
    if exe.exists()and os.environ.get('CUDA_VISIBLE_DEVICES')!='-1':
        try:
            s=subprocess.check_output([str(exe),'--query-gpu=memory.total,compute_cap,driver_version','--format=csv,noheader,nounits','-i','0'],timeout=12,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW).decode()
            vram,cap,driver=s.strip().split(',')
            ok=int(vram)>=5120 and float(cap)>=8 and int(driver.strip().split('.')[0])>=570
        except Exception:pass
    if request=='gpu' and not ok:raise RuntimeError('没有检测到兼容的 NVIDIA 设备和驱动，请改选 CPU 或更新驱动。')
    return 'gpu'if ok else 'cpu'
def stage_file(z,row,dest):
    dest.parent.mkdir(exist_ok=True,parents=True)
    with z.open(row)as inp,dest.open('xb')as out:shutil.copyfileobj(inp,out,1024*1024)
def extract(archive,dest,site):
    with zipfile.ZipFile(archive)as z:
        for row in z.infolist():
            if row.is_dir():continue
            parts=PurePosixPath(row.filename).parts
            if not parts or '\\'in row.filename or ':'in row.filename or '..'in parts or row.filename.startswith('/') or (row.external_attr>>16)&0o170000==0o120000:
                raise RuntimeError('非法归档路径')
            target=site
            if parts[0].endswith('.data'):
                if parts[1]=='data':target=dest
                elif parts[1] not in ('purelib','platlib'):raise RuntimeError('不支持的 wheel 类型')
                parts=parts[2:]
            stage_file(z,row,target.joinpath(*parts))
def smoke(home,profile):
    cmd=[str(home/'asr/python.exe'),'-I','-B','-X','utf8','-c',"""import sys
if sys.argv[1]=='gpu':sys.path.insert(0,sys.argv[2])
import torch,ctranslate2,av,onnxruntime,numpy,pyjson5,pypinyin,safetensors,transformers
from transformers import WhisperFeatureExtractor
from faster_whisper import WhisperModel
print('环境：Python',sys.version.split()[0],'/ Torch',torch.__version__,'/ CT2',ctranslate2.__version__)
if sys.argv[1]=='gpu' and (not torch.cuda.is_available() or 'CUDAExecutionProvider' not in onnxruntime.get_available_providers()):raise RuntimeError('CUDA unavailable')""",profile,str(home/'ort-gpu')]
    subprocess.run(cmd,cwd=ROOT,timeout=180,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
def verify_runtime(home,profile,thorough):
    try:
        info=boot.read(home/'installed.json')
        if info['lock']!=boot.sha(LOCK) or info['profile']!=profile:return False
        files=info['files']
        if 'asr/python.exe' not in files or len(files)<100:return False
        for k,(size,mtime,h) in files.items():
            p=home/k
            if not p.is_relative_to(home)or '..' in Path(k).parts or p.is_symlink():return False
            st=p.stat()
            if size!=st.st_size or ((thorough or st.st_mtime_ns!=mtime) and boot.sha(p)!=h):return False
        return True
    except (ValueError,TypeError,KeyError,OSError):return False
def install(profile,offline,thorough,passive):
    home=ROOT/'runtime'
    lock=boot.read(LOCK)
    if home.is_symlink()or home.is_junction():raise RuntimeError('请勿使用链接作为运行目录')
    if verify_runtime(home,profile,thorough):
        note('已复用本地 '+profile.upper()+' 环境');return
    if passive:raise RuntimeError('运行环境不完整，请点击配置与修复。')
    cache=boot.inside(ROOT,'work/packages')
    items=[x for x in lock['packages']if x['profile']in (profile,'all')]
    if shutil.disk_usage(ROOT).free<((12 if profile=='gpu'else 6)*1024**3):raise RuntimeError('磁盘可用空间不足：CPU 需 6 GiB；GPU 需 12 GiB。')
    note('准备 '+profile.upper()+' 环境，核对 '+str(len(items))+' 项依赖')
    acquire(items,cache,offline)
    with tempfile.TemporaryDirectory(dir=ROOT/'work',prefix='stage-') as tmp:
        staged=Path(tmp)
        for group in ['asr','ort-gpu']:(staged/group).mkdir()
        seed=ROOT/'work/seed'
        for key in lock['seed']['files']:
            shutil.copyfile(seed/key,staged/'asr'/key)
        (staged/'asr/python314._pth').write_bytes(b'python314.zip\r\n.\r\nLib\\site-packages\r\nimport site\r\n')
        for x in items:
            site=staged/'ort-gpu' if x['name']=='onnxruntime-gpu' else staged/'asr/Lib/site-packages'
            note('安装 '+x['name']+' '+x['version'])
            extract(cache/x['file'],staged/'asr',site)
        note('验证运行库可加载性')
        smoke(staged,profile)
        files={}
        for p in staged.rglob('*'):
            if p.is_file():
                st=p.stat();files[p.relative_to(staged).as_posix()]=[st.st_size,st.st_mtime_ns,boot.sha(p)]
        boot.atomic(staged/'installed.json',dict(profile=profile,lock=boot.sha(LOCK),files=files))
        previous=ROOT/'work'/('previous-'+uuid.uuid4().hex)
        if home.exists():
            if home.is_symlink() or home.is_junction() or not (home/'installed.json').is_file():
                raise RuntimeError('检测到非本版运行库，请解压到新目录。')
            home.rename(previous)
        try:staged.rename(home)
        except BaseException:
            if previous.exists():previous.rename(home)
            raise
        if previous.exists():
            note('已保留上一套环境：work/'+previous.name)
    note('依赖安装完成')
def main():
    request=sys.argv[1]
    passive='--check'in sys.argv
    offline=passive or '--offline'in sys.argv
    with boot.single(boot.configure(ROOT)):
        if sys.version_info[:2]!=(3,14) or sys.maxsize<=2**32:raise RuntimeError('需要 Python 3.14 x64')
        profile=detect(request)
        if request=='cpu' and (ROOT/'runtime/installed.json').exists() and not ('--setup'in sys.argv and not offline):
            try:
                if boot.read(ROOT/'runtime/installed.json')['profile']=='gpu':profile='gpu'
            except Exception:pass
        note('环境检测：'+profile.upper())
        if profile=='gpu' and (offline or request=='auto') and (ROOT/'work/cpu-only').exists() and request!='gpu':
            profile='cpu';note('已选择 CPU 兼容模式')
        try:install(profile,offline,'--setup' in sys.argv or passive,passive)
        except (RuntimeError,OSError,subprocess.SubprocessError) as e:
            if profile!='gpu' or request=='gpu' or passive:raise
            note('GPU 初始化失败，改用 CPU：'+str(e)[:110]);install('cpu',offline,False,False)
            (ROOT/'work/cpu-only').touch()
        if profile=='gpu' and request=='gpu':(ROOT/'work/cpu-only').unlink(missing_ok=True)
if __name__=='__main__':
    try:main()
    except Exception as ex:
        print('配置失败：'+str(ex)[:280],file=sys.stderr,flush=True);sys.exit(2)
