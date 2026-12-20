"""Local integrity check; does not access any input audio or network."""
import sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import boot146 as boot
def main():
    manifest=boot.read(ROOT/'portable146.json')
    for path,want in manifest['small'].items():
        if boot.sha(boot.inside(ROOT,path))!=want:raise SystemExit('source mismatch: '+path)
    base,enh,names=boot.select_profile(ROOT,'off')
    if len(base)!=11 or not enh or names or [k for k,v in base.items() if v.get('repo')not in boot.PUBLIC]!=['models/direct/model.bin']:
        raise SystemExit('invalid default model list')
    for k,item in base.items():
        ok=boot.matches(boot.inside(ROOT,k),item)
        print('OK' if ok else 'NEEDS SETUP',k)
    actual,_,names=boot.select_profile(ROOT,'auto')
    print('names available:',names,' selected assets:',len(actual))
    if '--offline' in sys.argv:boot.verify(ROOT,False,only=base)
    print('PASS')
if __name__=='__main__':main()
