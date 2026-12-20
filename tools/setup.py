"""Build and bootstrap from the source distribution on Windows x64."""
from pathlib import Path
import os, sys, subprocess, struct, hashlib, json
root=Path(__file__).resolve().parents[1]
def cmd(*args):
    subprocess.run([str(a) for a in args],cwd=root,check=True)
def build():
    cs=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    libs=['System.IO.Compression.dll','System.IO.Compression.FileSystem.dll','System.Xaml.dll','System.Core.dll','System.Windows.Forms.dll','System.Web.Extensions.dll','System.Drawing.dll']
    libs.extend(str(cs.parent/'WPF'/(n+'.dll'))for n in ('WindowsBase','PresentationCore','PresentationFramework'))
    cmd(cs,'/nologo','/platform:x64','/target:winexe','/codepage:65001','/optimize+','/out:'+str(root/'Faster-Whisper-ASMR-Studio.exe'),'/resource:'+str(root/'ui/Studio.xaml')+',Studio.xaml','/win32icon:'+str(root/'ui/studio.ico'),*['/reference:'+x for x in libs],root/'ui/WindowsHost.cs')
if __name__=='__main__':
    if os.name!='nt' or struct.calcsize('P')!=8:sys.exit('需要 Windows x64')
    def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    manifest=root/'tools/integrity.json'
    if sha(manifest) not in (root/'ui/WindowsHost.cs').read_text('utf8'):sys.exit('源码清单与启动器不符。')
    for name,h in json.loads(manifest.read_bytes()).items():
        if sha(root/name)!=h:sys.exit('源码校验不符：'+name)
    build()
