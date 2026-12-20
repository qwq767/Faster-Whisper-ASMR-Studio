"""111 production stage; receives only audio timing and original 135 text from this run."""
from pathlib import Path
import sys,os,time,json,collections,subprocess,hashlib
E=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(E/'scripts'))
from api097 import load,save,sha,api,Segment
from nom111 import select,rare
from repair import make
from compare import play

def main(tmp,mode):
    t0=time.perf_counter()
    packet=load(tmp/'batch.json')
    base=Path(packet['folder']).resolve(strict=True)
    if base.parent!=(E/'translations').resolve():raise ValueError('output scope')
    stage=tmp/'post';stage.mkdir()
    rows=[];speech={};media={};tracks={};seen=set()
    for n,f in enumerate(packet['audio'],1):
        stream='s%04d'%n;prefix=Path(f['prefix'])
        if prefix.parent.resolve().parent!=base:raise ValueError('track scope')
        group='session'
        speech[stream]=f['speech'];d=sha(Path(f['path']))
        media[stream]=dict(path=f['path'],sha=d)
        if d in seen:group=stream
        seen.add(d)
        tracks[stream]=(prefix,[])
        for i,x in enumerate(f['rows'],1):
            a,b=x['start'],x['end'];k=stream+'-'+str(i)
            voiced=sum(max(0,min(b,y)-max(a,z))for z,y in speech[stream])
            rows.append(dict(k=k,group=group,stream=stream,split='mp3',text=x['text'],start=a,end=b,voiced=voiced,prob=0))
            tracks[stream][1].append(k)
    bykey={x['k']:x for x in rows}
    save(stage/'blind.json',rows);save(stage/'media.json',media);save(stage/'speech.json',speech)
    save(stage/'primary.json',dict(sha=sha(stage/'blind.json'),media=sha(stage/'media.json')))
    print('111 | 本地姓名候选与声学核验，音轨',len(tracks),'字幕',len(rows),flush=True)
    if rows:
        subprocess.run([sys.executable,'-I','-B','-X','utf8',str(E/'scripts/ner.py'),str(stage/'blind.json'),str(stage/'ner.json'),mode],check=True)
        raw=load(stage/'ner.json')
    else:raw=[]
    direct,expanded=select(bykey,raw);special=rare(bykey,raw,expanded)
    save(stage/'expanded.json',expanded);save(stage/'rare.json',special)
    V=collections.defaultdict(list)
    if expanded or special:
        import run
        subprocess.run([str(run.py),'-I','-B','-X','utf8',str(E/'scripts/acoustic.py'),str(stage),mode],check=True)
        for z in load(stage/'views_trim.json'):V[z['id']].append(z)
        assert set(expanded)|set(special)==set(V)
    plans,extra,votes=make(bykey,direct,expanded,raw,special,V)
    edits,why,sec=play(E/'app/names_support.py',rows,plans,extra)
    writer=api(E/'app/names_support.py').SubWriter
    destination=base/'111';staged=base/'.writing111'
    if destination.exists():raise FileExistsError(destination)
    staged.mkdir()
    for stream,(original,idx) in tracks.items():
        folder=staged/original.parent.name;folder.mkdir()
        seq=[Segment(bykey[k]['start'],bykey[k]['end'],edits.get(k,bykey[k]['text'])) for k in idx]
        from jobs147 import formats_for,start_ms,on_screen
        source=media[stream]['path']
        seq=on_screen(seq,start_ms(source))
        for ext in formats_for(source):
            path=folder/(original.name+'.'+ext)
            getattr(writer,ext)(seq,str(path))
            if seq and not path.stat().st_size:raise ValueError('empty subtitles')
            if ext=='srt':
                lines=[a.strip()for a in path.read_text('utf8').splitlines()if ' --> 'in a]
                assert lines==[writer.srt_timestamp(x.start)+' --> '+writer.srt_timestamp(x.end)for x in seq]
    summary=dict(profile='125_P75_135_NAME_111',mode=mode,tracks=len(tracks),cues=len(rows),probes=len(V),changes=len(edits),seconds=round(time.perf_counter()-t0,3),names=votes,edits=[dict(id=k,source=bykey[k]['text'],result=v,mode=why[k][0])for k,v in edits.items()])
    save(staged/'111.json',summary);staged.rename(destination)
    print('111 | 完成，姓名调整',len(edits),'处；最终字幕：',destination,flush=True)
if __name__=='__main__':
    main(Path(sys.argv[1]),sys.argv[2])
