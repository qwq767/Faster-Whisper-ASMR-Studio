"""Offline-first release bootstrap. Only pinned public model assets can be fetched."""
from pathlib import Path
import http.client
import os,sys,time,json,hashlib,urllib.request,urllib.parse,tempfile,shutil,contextlib,msvcrt,uuid,ssl
ROOT=Path(__file__).resolve().parents[1]
MODEL_PIN='6f3cf9c5584ac5b230bab97d64382165bf4f71b9b9434872a5b13acda123e39b'
PUBLIC={'TransWithAI/Whisper-Vad-EncDec-ASMR-onnx','Casually/uie-nano','openai/whisper-base','chickenrice0721/whisper-large-v2-translate-zh-v0.2-st-ct2'}
def sha(path):
    with path.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(path):return json.loads(path.read_bytes())
def atomic(p,value):
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=p.parent,prefix='.saving-',delete=False)as f:
        tmp=Path(f.name)
        json.dump(value,f,ensure_ascii=False,allow_nan=False)
        f.flush();os.fsync(f.fileno())
    try:os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)
def inside(base,rel):
    p=base/rel
    if Path(rel).is_absolute() or '..'in Path(rel).parts or not p.resolve().is_relative_to(base.resolve()):
        raise ValueError('拒绝非本地目录：'+str(rel))
    for x in [p,*p.parents]:
        if x==base:break
        if x.is_symlink() or x.is_junction():raise ValueError('不允许通过链接写入：'+str(rel))
    return p
def model_list():
    p=ROOT/'models146.json'
    if not p.is_file()or sha(p)!=MODEL_PIN:raise ValueError('模型白名单已改变或缺失，不能联网修复。请恢复 models146.json。')
    return read(p)
def configure(root):
    for rel in ('work','work/146','work/146/cache','work/146/jobs','translations','work/hf','work/torch'):
        p=inside(root,rel);p.mkdir(parents=True,exist_ok=True)
        if rel in ('work/146','translations'):
            with tempfile.TemporaryFile(dir=p):pass
    os.environ.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TRANSFORMERS_OFFLINE='1',
        TOKENIZERS_PARALLELISM='false',HF_HOME=str(root/'work/hf'),TORCH_HOME=str(root/'work/torch'))
    return root/'work/146'
@contextlib.contextmanager
def single(state):
    with inside(state,'instance.lock').open('a+b') as f:
        f.seek(0)
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as e:raise ValueError('另一个 146 任务正在运行，请等它结束。')from e
        try:yield
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
def fetch(item,tmp):
    import network153 as net
    if item.get('repo')not in PUBLIC:raise ValueError('禁止下载该文件')
    path=item['repo']+'/resolve/'+item['revision']+'/'+item['filename']
    net.fetch('HF',path,item['bytes'],item['sha256'],tmp)
def matches(path,item):
    return path.is_file() and path.stat().st_size==item['bytes'] and sha(path)==item['sha256']
def select_profile(root,names='auto'):
    """Select one translator. Optional modules never cause a silent weight change."""
    catalog=model_list()
    if names not in ('auto','on','off'):raise ValueError('未知姓名模式')
    core=[k for k in catalog if k.startswith(('engine/','models/direct/'))]
    extra=[k for k in catalog if k.startswith(('models/ja/','models/uie/'))]
    use=False
    if names!='off':
        try:
            use=all(matches(inside(root,k),catalog[k]) for k in extra if k.startswith('models/ja/'))
            if use and names=='auto':
                use=all(matches(inside(root,k),catalog[k]) for k in extra if k.startswith('models/uie/'))
        except (OSError,ValueError):
            if names=='on':raise
            use=False
        if names=='on' and not use:
            raise ValueError('姓名识别需要匹配的本地日语组件。可关闭姓名识别继续翻译。')
    active=core+(extra if use else [])
    return {k:catalog[k] for k in active},True,use

def restore_archive(root,rel,item,emit):
    import zipfile
    package='ChickenRice-152-Windows-x64-local.zip'
    for z in (root/package,root.parent/package):
        if not z.is_file() or z.is_symlink():continue
        dest=inside(root,rel)
        try:
            with zipfile.ZipFile(z)as arc:
                if rel not in arc.namelist() or arc.getinfo(rel).file_size!=item['bytes']:continue
                if shutil.disk_usage(root).free<item['bytes']+32*1024**2:raise ValueError('恢复临时空间不足')
                dest.parent.mkdir(exist_ok=True,parents=True)
                tmp=dest.with_name('.restore-'+uuid.uuid4().hex)
                try:
                    emit('正在从离线包恢复：'+rel)
                    with arc.open(rel)as src,tmp.open('xb')as out:shutil.copyfileobj(src,out,1024**2)
                    if not matches(tmp,item):continue
                    if dest.exists():
                        backup=inside(root,'work/146/quarantine');backup.mkdir(exist_ok=True,parents=True)
                        shutil.copyfile(dest,backup/(uuid.uuid4().hex+'-'+dest.name))
                    os.replace(tmp,dest)
                    return True
                finally:tmp.unlink(missing_ok=True)
        except zipfile.BadZipFile:continue
    return False

def model_source(root):
    config=inside(root,'P75.source')
    if config.is_file():
        lines=config.read_text('utf-8-sig').strip()
        sources=[x.strip() for x in lines.splitlines() if x.strip()]
        if len(sources)>5 or any(len(s)>2048 or '\x00' in s for s in sources):raise ValueError('P75.source 每行一个来源，最多 5 行。')
        return sources
    if any(p.is_file() for p in (root/'P75.bin',root.parent/'P75.bin',root/'model.bin')):return []
    public=inside(root,'P75.public.txt')
    if not public.is_file():return []
    if public.stat().st_size>16384:raise ValueError('P75 公共配置过大')
    sources=[s.strip() for s in public.read_text('utf-8-sig').splitlines() if s.strip() and not s.strip().startswith('#')]
    if len(sources)>5:raise ValueError('P75 公共来源过多')
    for v in sources:
        u=urllib.parse.urlsplit(v)
        if not v.startswith('https://') or not u.hostname or u.username is not None or u.fragment or u.query or len(v)>2048:
            raise ValueError('P75 公共来源只允许无凭证 HTTPS 直链')
    return sources
def restore_primary(root,item,allow_net,emit):
    manual=os.environ.get('STUDIO_P75_FILE','')
    sources=[manual] if manual else model_source(root)
    if not sources:sources=['']
    if not allow_net:
        sources=[s for s in sources if not s.startswith(('http://','https://'))]or ['']
    for i,src in enumerate(sources):
        try:
            return restore_one(root,item,allow_net,emit,src)
        except (ValueError,OSError,EOFError,http.client.HTTPException)as e:
            if i+1==len(sources):
                if not src:raise
                raise ValueError('P75 指定来源均未通过。请检查来源、空间或 SHA-256；不会切换到原版。')from None
            emit('正在配置 P75：来源 %d 失败，切换至指定备选来源。'%(i+1))
def restore_one(root,item,allow_net,emit,src):
    dest=inside(root,'models/direct/model.bin')
    explicit=None;remote=None
    if src:
        if src.startswith(('https://','http://')):
            u=urllib.parse.urlsplit(src)
            local=u.scheme=='http' and u.hostname=='127.0.0.1'
            if not u.hostname or u.username or u.password or u.fragment or not(local or u.scheme=='https'):
                raise ValueError('模型源只支持 HTTPS 或本机环回测试。')
            remote=src
        else:
            explicit=Path(src)
            if not explicit.is_absolute():explicit=inside(root,src)
    candidates=[] if src else [root/'P75.bin',root.parent/'P75.bin',root/'model.bin']
    if explicit:candidates.insert(0,explicit)
    source=next((p for p in candidates if p.is_file()and p.stat().st_size==item['bytes'] and p.resolve()!=dest.resolve()),None)
    if source is None and (not remote or not allow_net):
        raise ValueError('未找到 P75。请导入合并 CT2 model.bin，或提供 P75.bin、配套离线包或 P75.source。')
    if shutil.disk_usage(root).free<item['bytes']+64*1024**2:raise ValueError('导入 P75 至少需要 3 GiB 可用空间。')
    dest.parent.mkdir(exist_ok=True,parents=True)
    tmp=dest.with_name('.p75-'+uuid.uuid4().hex)
    class OnlyHTTPS(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            v=urllib.parse.urlsplit(newurl)
            if local or v.scheme!='https' or v.username or v.password:raise ValueError('拒绝模型源跳转')
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    try:
        if source is not None:
            emit('正在校验并导入本机 P75…');stream=source.open('rb')
        else:
            emit('正在下载指定的 P75…')
            op=urllib.request.build_opener(OnlyHTTPS(),*([urllib.request.ProxyHandler({})]if local else []))
            try:stream=op.open(urllib.request.Request(remote,headers={'Accept-Encoding':'identity'}),timeout=100)
            except Exception:raise ValueError('P75 下载失败，请检查来源地址或改用本地文件。')from None
        h=hashlib.sha256();count=0
        with stream,tmp.open('xb')as target:
            while block:=stream.read(1024**2):
                count+=len(block)
                if count>item['bytes']:raise ValueError('P75 大小不符')
                h.update(block);target.write(block)
                if not count%(128*1024**2):emit('正在配置 P75：%d%%'%(count*100/item['bytes']))
            target.flush();os.fsync(target.fileno())
        if count!=item['bytes'] or h.hexdigest()!=item['sha256']:
            raise ValueError('P75 校验失败，拒绝安装非本版本文件。')
        if dest.exists():
            q=inside(root,'work/146/quarantine');q.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(dest,q/(uuid.uuid4().hex+'-model.bin'))
        os.replace(tmp,dest)
        emit('P75 完整性校验通过。')
    finally:tmp.unlink(missing_ok=True)

def verify(root,allow_net,emit=print,only=None,only_check=False):
    models=model_list()
    if only is None:only=select_profile(root,'auto')[0]
    models={k:models[k] for k in only}
    import network153 as net
    net.start_phase('辅助模型',[(i['sha256'],i['bytes'])for k,i in models.items() if i.get('repo') in PUBLIC and not matches(inside(root,k),i)])
    changed=[];errors=[]
    for rel,item in sorted(models.items(),key=lambda kv:kv[0]=='models/direct/model.bin'):
        p=inside(root,rel)
        if matches(p,item):continue
        if not only_check and not (rel=='models/direct/model.bin' and (os.environ.get('STUDIO_P75_FILE') or model_source(root))) and restore_archive(root,rel,item,emit):
            changed.append(rel);continue
        if rel=='models/direct/model.bin' and not only_check:
            if errors:raise ValueError('缺失辅助文件：'+'；'.join(errors))
            restore_primary(root,item,allow_net,emit)
            changed.append(rel);continue
        if item.get('repo')not in PUBLIC:
            errors.append(rel+'（仅支持匹配的本地组件，请把完整离线 ZIP 放在程序目录或上一级后再次配置）');continue
        if not allow_net:
            errors.append(rel+'（请运行首次配置与修复）');continue
        if p.exists() and not p.is_file():raise ValueError('目标不是文件：'+rel)
        if shutil.disk_usage(root).free<item['bytes']+32*1024**2:raise ValueError('缺少模型下载暂存空间')
        p.parent.mkdir(parents=True,exist_ok=True)
        emit('正在补齐公开文件：'+rel)
        tmp=p.with_name('.fetch-'+uuid.uuid4().hex)
        try:
            fetch(item,tmp)
            if not matches(tmp,item):raise ValueError('大小或 SHA-256 不匹配')
            if p.exists():
                backup=inside(root,'work/146/quarantine')
                backup.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(p,backup/(uuid.uuid4().hex+'-'+p.name))
            os.replace(tmp,p)
            if not matches(p,item):raise ValueError('写入后文件校验失败：'+rel)
            changed.append(rel)
        finally:tmp.unlink(missing_ok=True)
    if errors:raise ValueError('文件缺失或校验失败：'+'；'.join(errors))
    return dict(verified=len(models),public=sum('repo'in x for x in models.values()),repaired=changed)
