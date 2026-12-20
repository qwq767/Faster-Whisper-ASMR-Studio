"""Local components only. Never uploads, downloads, or imports source code."""
from pathlib import Path
import argparse, os, shutil, sys, tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import boot146 as boot

def main():
    cli=argparse.ArgumentParser(description='从已获许可的本机模型目录导入可选组件。不会覆盖现有文件。')
    cli.add_argument('source',type=Path,help='含 direct、ja 或 uie 的 models 目录')
    cli.add_argument('--primary',action='store_true',help='导入与清单一致的本地 CT2 增强模型')
    cli.add_argument('--names',action='store_true',help='导入 ja 和 uie 姓名识别组件')
    args=cli.parse_args()
    if not (args.names or args.primary):cli.error('请指定 --primary 或 --names')
    source=args.source.resolve(strict=True)
    catalog=boot.model_list()
    want=(['direct'] if args.primary else [])+(['ja','uie'] if args.names else [])
    with boot.single(boot.configure(ROOT)):
        pairs=[]
        for key,item in catalog.items():
            _,group,file=key.split('/') if key.startswith('models/') else ('','','')
            if group not in want:continue
            src=boot.inside(source,group+'/'+file)
            dst=boot.inside(ROOT,key)
            if dst.exists():
                if boot.matches(dst,item):continue
                raise ValueError('目标已有不同版本，请先手动备份并移走：'+key)
            if not boot.matches(src,item):raise ValueError('文件缺失或不匹配：'+key)
            pairs.append((src,dst,item))
        if shutil.disk_usage(ROOT).free<sum(m['bytes'] for _,_,m in pairs)+33554432:raise ValueError('剩余磁盘空间不足')
        with tempfile.TemporaryDirectory(dir=ROOT/'work',prefix='import-')as tmp:
            stage=[]
            for i,(src,dst,item) in enumerate(pairs):
                target=Path(tmp)/str(i)
                shutil.copyfile(src,target)
                if not boot.matches(target,item):raise ValueError('复制校验失败')
                stage.append((target,dst))
            for target,dst in stage:
                dst.parent.mkdir(parents=True,exist_ok=True)
                if dst.exists():raise FileExistsError(dst)
                target.rename(dst)
        print('已导入并校验',len(pairs),'个文件；下次启动可使用：',', '.join(want))
if __name__=='__main__':
    try:main()
    except (OSError,ValueError)as exc:sys.exit(str(exc))
