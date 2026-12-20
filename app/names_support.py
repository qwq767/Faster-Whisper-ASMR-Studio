def _normalize_merge_text(text: str) -> str:
    return " ".join(text.strip().split())

def _max_segment_end(start: int, end: int, max_duration_ms: int | None) -> int:
    if max_duration_ms is None or max_duration_ms <= 0:
        return end
    return min(end, start + max_duration_ms)

def _smart_split(start, end, text, cap, speech=()):
    """Times in ms. VAD spans already mapped to the original audio; never consult reference text."""
    import re
    if not cap or cap <= 0 or end - start <= cap:
        return [Segment(start, end, text)]
    voiced = sorted((max(start,a), min(end,b)) for a,b in speech if b>start and a<end and b>a)
    gaps = [(a,b) for (_,a),(b,_) in zip(voiced,voiced[1:]) if b-a>=350]
    parts = []
    while end - start > cap:
        duration = end-start
        n = (duration+cap-1)//cap
        chars = [m.start() for m in re.finditer(r'[\w\u3040-\u30ff]',text)]
        if len(chars)<n:
            # A single token cannot legitimately be repeated to fill the rest.
            # Preserve its onset, shift only to a known first speech interval.
            pos = min(end-cap, next((a for a,b in voiced if a>=start),start))
            parts.append(Segment(pos,pos+cap,text))
            return parts
        aim = duration/n
        lo = max(1, duration-(n-1)*cap, int(.48*aim))
        hi = min(cap,duration-(n-1))
        choices = []
        for k in range(1,len(chars)-n+2):
            j = chars[k]
            sep = text[chars[k-1]+1:j]
            if any(c in sep for c in '。！？?!；;'): penalty = 0.
            elif sep: penalty = .06
            elif text[j:].startswith(('但是','那么','可是','所以','只是','然后','因为','不过','已经','还是','这样')): penalty = .18
            elif text[j] in '把被' or re.match(r'(.)(?:一|了)\1',text[j:]):penalty=.13
            elif text[j-1] in '的地着过和':penalty=.23
            else: penalty = .62
            if not sep and text[j+1:j+2]=='得':penalty+=.46
            if not sep and text[j-1] in '就一很再更都也从被在将让把没要不正':penalty+=.54
            if not sep and text[j:].startswith(('把','被','用','让','请','我','你','他','她')):penalty-=.18
            frac = k/len(chars)
            if n==2 and len(chars)>=6 and (k==1 or k==len(chars)-1):penalty+=.42
            if not sep and text[chars[k-1]:j+1].isascii():penalty+=.6
            if not sep and text[j] in '的地得了吧嘛啊呢着过吗':penalty+=.25
            target = round(duration*frac)
            pos = start+min(hi,max(lo,target))
            def cost(a,b):
                return penalty + abs((a-start)+(b-a)/2-aim)/duration*.86 + abs(a-start-frac*(duration-(b-a)))/duration*1.38
            choices.append((cost(pos,pos),j,pos,pos))
            for a,b in gaps:
                if start+int(aim*.42)<=a<=start+cap and end-b<=(n-1)*cap and end-b>=max(n-1,int(aim*.42)):
                    left,right=(a,b) if b-a>=900 else ((a+b)//2,)*2
                    if left-start<=cap and end-right<=(n-1)*cap:
                        choices.append((cost(left,right)-min(.26,.10+(b-a)/16000),j,left,right))
        _,j,left,right = min(choices)
        parts.append(Segment(start,left,text[:j].rstrip()))
        start,text=right,text[j:].lstrip()
    parts.append(Segment(start,end,text))
    return parts

def enforce_segment_timeline(segments: list[Segment], max_duration_ms: int | None = None, *, speech=()) -> list[Segment]:
    normalized: list[Segment] = []
    for segment in sorted((s for s in segments if s.text.strip()), key=lambda s: (s.start, s.end)):
        start = max(segment.start, normalized[-1].end if normalized else segment.start)
        if segment.end > start:
            normalized.extend(_smart_split(start,segment.end,segment.text,max_duration_ms,speech))
    return normalized

def incomplete_reason(text, ns, duration_ms):
    """Reject silence, reactions, repetitions and completed questions before retry."""
    import re
    if not (0 <= ns < .10 and 1100 <= duration_ms <= 30000):
        return ''
    raw = text.strip()
    s = raw.rstrip('….,，、 \t')
    if len(s)<3 or re.search(r'[。！？!?]$|[0-9A-Za-z\ufffd]|(.{2,6})\1\1',s):
        return ''
    if re.search(r'(?<![大土目场])地$|(?:正在|更加|非常|特别|突然|已经|好像|一边|继续|越来越|慢慢|好好|往里[面边]?|往外[面边]?|朝着|向着|就会|就要|只能|想要把|是为了|然后就|的话就|一定要|我会|我就|你就|也要|就这样把|被|把)$',s):
        return 'open-predicate'
    if re.search(r'(?:[ ，。…]|^)[^，。…]{2,12}(享受|体验|感受|准备|尝试|开始|继续|想要|需要|期待)$',s) and len(s)>=8:
        return 'open-object'
    if s!=raw and len(s)>=4 and re.search(r'的话$|之后$|像这样$|那么就$|不小心就$|(?:虽然|只要|如果|一边|为了|对你|用手|因为)[^，。…]{0,12}$',s):
        return 'unfinished-clause'
    return ''

def local_retry(text, ns, duration_ms, decode):
    """Re-decode only the same local waveform. No external text, prompts or extra audio.
    decode(view) returns n-best [(text, no_speech_prob, length-normalized score)]."""
    import re
    reason=incomplete_reason(text,ns,duration_ms)
    trace=dict(reason=reason,views=[],decision='skip')
    if not reason:return text,trace
    def norm(v):return ''.join(c for c in v if c.isalnum())
    head=norm(text)
    support=[]
    for view in (0,1):
        beam=decode(view)
        trace['views'].append(beam)
        ok={}
        for i,(v,p,s) in enumerate(beam):
            if not (p<.30 and i<3 and s>=beam[0][2]-.18):continue
            flat=norm(v)
            if not flat.startswith(head):continue
            tail=flat[len(head):]
            if not (2<=len(tail)<=min(10,3+len(head)//2)):continue
            if re.search(r'[^\u3400-\u9fff]|(.)\1\1|(.{2,4})\2|先生|小姐|前辈|主人|哥哥|姐姐|大人|同学|酱',tail):continue
            if tail in head or not tail.strip('呀嗯啊哈哦呢嘛啦吧哟唔噢呜的了哎耶噗'):continue
            if incomplete_reason(v,0.,duration_ms):continue
            ok.setdefault(tail,(i,v))
        support.append(ok)
    both=support[0].keys() & support[1].keys()
    # A forced continuation / a low-ranked alternative cannot overrule both top beams.
    for tail in sorted(both,key=lambda t:(support[0][t][0]+support[1][t][0],t)):
        a,b=support[0][tail],support[1][tail]
        if min(a[0],b[0])!=0:continue
        trace['decision']='agree'
        return (a if a[0]<=b[0] else b)[1],trace
    trace['decision']='keep'
    return text,trace

def _smart_support(segment, speech):
    """Map a cue to ordered, non-contiguous original-axis speech supports (ms)."""
    return [(max(l,segment.start),min(h,segment.end)) for l,h in speech
            if min(h,segment.end)>max(l,segment.start)]

def _smart_project(segments, speech, inner_gaps, threshold=15000, pad=500):
    """Blank only centers of long within-chunk VAD gaps. Never duplicate a word."""
    import re
    if threshold <= 2*pad or pad<0:raise ValueError("invalid gap guard")
    holes=sorted((l+pad,r-pad) for l,r in inner_gaps if r-l>=threshold)
    result=[];audit=[]
    for x in segments:
        spans=[(x.start,x.end)]
        for a,b in holes:
            if a>=x.end:break
            if b<=x.start:continue
            spans=[(ll,hh)for l,h in spans for ll,hh in ((l,min(h,a)),(max(l,b),h))if hh>ll]
        if spans==[(x.start,x.end)]:
            result.append(x);continue
        support=_smart_support(x,speech)
        def mass(pair):
            return sum(max(0,min(h,pair[1])-max(l,pair[0]))for l,h in support)
        spans=[v for v in spans if mass(v)>0 and v[1]-v[0]>=500]
        parts=[];remaining=x.text
        for i,(l,h)in enumerate(spans):
            if i+1==len(spans):
                parts.append(Segment(l,h,remaining));break
            aim=mass((l,h))/max(1,sum(mass(v)for v in spans[i:]))
            choices=[]
            for match in re.finditer(r'[，。！？；…、,.?!; \t]+',remaining):
                j=match.end();u=remaining[:j].rstrip();v=remaining[j:].lstrip()
                if sum(c.isalnum()for c in u)<2 or sum(c.isalnum()for c in v)<2:continue
                choices.append((abs(j/len(remaining)-aim),u,v))
            if not choices or min(choices)[0]>.35:
                # No reliable lexical boundary, e.g. one name. Anchor it once only.
                if i==0 and spans:
                    l,h=max(spans,key=mass);parts=[Segment(l,h,x.text)]
                else:parts=[]
                break
            _,u,remaining=min(choices);parts.append(Segment(l,h,u))
        if not parts or any(sum(c.isalnum()for c in s.text)*1000>14*(s.end-s.start)for s in parts):
            parts=[x]
        if ''.join(''.join(p.text for p in parts).split())!=''.join(x.text.split()):
            raise ValueError('lossy subtitle projection')
        audit.append(dict(action='support' if parts!=[x]else 'preserve',start=x.start,end=x.end,
                          speech=support,output=[(p.start,p.end)for p in parts]))
        result.extend(parts)
    return result,audit

def _smart_windows(prob, duration, retained, threshold=.35, min_ms=150):
    """Secondary VAD on 20ms probabilities [channel,frame]. Primary decisions are immutable."""
    import numpy as np
    n=min(prob.shape[1],(duration+19)//20)
    peak=prob[:,:n].max(axis=0)
    def edges(mask):
        b=np.diff(np.r_[False,mask,False].astype('i1'))
        return list(zip(np.flatnonzero(b==1).tolist(),np.flatnonzero(b==-1).tolist()))
    free=np.ones(n,dtype=bool)
    for l,r in retained:free[max(0,l//20):min(n,(r+19)//20)]=False
    groups=[]
    for start,stop in edges(free):
        if (stop-start)*20<480:continue
        hit=[]
        for i,j in edges(peak[start:stop]>=threshold):
            if hit and i-hit[-1][1]<=4:hit[-1][1]=j
            else:hit.append([i,j])
        for i,j in hit:
            if int((peak[start+i:start+j]>=threshold).sum())*20<min_ms:continue
            a,b=start+i,start+j
            while a>start and peak[a-1]>=threshold-.15:a-=1
            while b<stop and peak[b]>=threshold-.15:b+=1
            if groups and a-groups[-1][1]<=24 and groups[-1][3]==stop:
                groups[-1][1]=max(groups[-1][1],b)
            else:groups.append([a,b,start,stop])
    out=[]
    for i,j,L,R in groups:
        l=max(20*L,i*20-240);h=min(duration,20*R,j*20+240)
        if not 480<=h-l<=30000:continue
        power=prob[:,i:j].mean(axis=1)
        channel=int(power.argmax())
        out.append(dict(start=l,end=h,left=max(20*L,l-200),right=min(duration,20*R,h+200),
                        channel=channel,peak=float(peak[i:j].max()),strength=float(power[channel])))
    return out

def _smart_confirm(pair):
    """Two acoustic views, same active speech; no references, no revival of rejected primary text."""
    import re
    def norm(v):return ''.join(c for c in v if c.isalnum())
    if len(pair)!=2 or any(not 0<=x['ns']<.30 for x in pair):return '', 'ns'
    a,b=[norm(x['text'])for x in pair]
    if a!=b:return '', 'disagree'
    if min(x['lp']for x in pair)<-1.0:return '', 'weak'
    if not 2<=len(a)<=52 or not a.strip('啊呀哦嗯哎哈呜唔噢咦哟欸诶哼嘿嘻呃'):
        return '', 'reaction'
    if re.search(r'[0-9A-Za-z]|(.)\1\1|(.{2,6})\2\2',a):return '', 'loop'
    return max(pair,key=lambda x:x['lp'])['text'].strip(),'accept'

def _smart_insert(segments,rescues):
    """Add only confirmed non-overlapping lines; never replace a primary cue."""
    out=list(segments);events=[]
    def norm(s):return ''.join(c for c in s if c.isalnum())
    for r in rescues:
        text,why=_smart_confirm(r['views'])
        l,h=r['start'],r['end']
        if h<=l or h-l>20000 or l<0:why='duration'
        if why=='accept' and any(x.start<h and l<x.end for x in out):why='occupied'
        if why=='accept' and any(x.start<h+2200 and l<x.end+2200 and norm(text)in norm(x.text)for x in out):why='duplicate'
        if why=='accept':out.append(Segment(l,h,text))
        events.append(dict(start=l,end=h,action=why,text=text))
    return sorted(out,key=lambda x:x.start),events

def _smart_assign(x, speech, gaps, threshold, cap):
    """Partition text on the compressed speech clock, before applying a display cap.

    Within a single decoder cue, wall time can be mostly removed audio. Only
    redistribute when both sides have usable support and a credible phrase cut.
    The old path is retained for low-evidence and multi-gap cases.
    """
    import re
    def weight(s):
        return sum(c.isalnum() for c in s)
    def compact(ss):
        return ''.join(''.join(t.text for t in ss).split())
    def viable(seg):
        return (500 <= seg.end-seg.start <= cap and weight(seg.text)>=2 and
                weight(seg.text)*1000<=12*(seg.end-seg.start))
    def cuts(s):
        for m in re.finditer(r'[，。、！？：；…,.?!;: \t]+',s):
            l,r=s[:m.end()].rstrip(),s[m.end():].lstrip()
            if min(weight(l),weight(r))<2:continue
            yield l,r
    holes=[(a,b) for a,b in gaps if b-a>=threshold and x.start<a<b<x.end]
    if len(holes)!=1 or weight(x.text)<6:return None
    a,b=holes[0]
    support=_smart_support(x,speech)
    left=[(l,r) for l,r in support if r<=a]
    right=[(l,r) for l,r in support if l>=b]
    size=lambda spans:sum(r-l for l,r in spans)
    L,R=size(left),size(right)
    if min(L,R)<450 or L+R>cap:return None
    if not left or not right or left[-1][1]!=a or right[0][0]!=b:return None
    # The previous policy supplies a fallback and the same two display envelopes.
    prior,_=_smart_project(_smart_split(x.start,x.end,x.text,cap,speech),speech,gaps,threshold)
    if len(prior)!=2 or prior[0].end>a+500 or prior[1].start<b-500:return None
    aim=L/(L+R)
    total=weight(x.text)
    def cost(l,r):
        penalty=0.
        if l[-1] not in '，。、！？；…,.?!;:':penalty+=.035
        if l[-1] in '把被让给就向很和的在':penalty+=.17
        if re.search(r'[，。]([嗯啊喂唔哦])[，。]$',l):penalty+=.10
        if re.match(r'[嗯啊喂唔哦][，。]',r):penalty-=.015
        if re.search(r'([\u3400-\u9fff]{2,5})$',l) and r.startswith(l[-2:]):penalty+=.12
        if r[0] in '了吧呢嘛着的':penalty+=.17
        return abs(weight(l)/total-aim)+penalty
    olderr=abs(weight(prior[0].text)/total-aim)
    if olderr<.20:return None
    candidates=sorted((cost(l,r),l,r) for l,r in cuts(x.text))
    if not candidates:return None
    err,l,r=candidates[0]
    if err>.21 or olderr-err<.12:return None
    if len(candidates)>1 and candidates[1][0]-err<.025:return None
    # Do not display a newly assigned long phrase in the preceding silence.
    onset=b if R>=3*L and weight(r)>weight(prior[1].text) else prior[1].start
    proposed=[Segment(prior[0].start,prior[0].end,l),Segment(onset,prior[1].end,r)]
    if not all(map(viable,proposed)):return None
    if compact(prior)!=compact(proposed) or compact(proposed)!=''.join(x.text.split()):return None
    # Refine a long side with multiple observed bursts. Snap the first clause
    # to a genuine pause, then place later clause starts by voiced duration.
    def refine(seg,spans):
        if len(spans)<2 or size(spans)<6500:return [seg]
        chunks=[];txt=seg.text;start=seg.start
        for i in range(len(spans)-1):
            e,nxt=spans[i][1],spans[i+1][0]
            if nxt-e<900:return [seg]
            choices=sorted((abs(weight(u)/weight(txt)-(e-spans[i][0])/size(spans[i:])),u,v)for u,v in cuts(txt))
            if not choices or choices[0][0]>.12:return [seg]
            _,u,txt=choices[0]
            chunks.append(Segment(start,max((e+nxt)//2,nxt-500),u))
            start=chunks[-1].end
        a0,b0=spans[-1]
        for u,v in cuts(txt):
            if u[-1] not in '，。！？…,.?!;':continue
            boundary=round(a0+(b0-a0)*weight(u)/weight(txt))
            if boundary-a0>=1000 and b0-boundary>=1300:
                chunks.append(Segment(start,boundary,u))
                start,txt=boundary,v
            break
        chunks.append(Segment(start,seg.end,txt))
        if not all(map(viable,chunks)) or compact(chunks)!=compact([seg]):return [seg]
        return chunks
    result=refine(proposed[0],left)+refine(proposed[1],right)
    if any(u.end>v.start for u,v in zip(result,result[1:])):return None
    return result,dict(action='speech_first',start=x.start,end=x.end,gap=[a,b],mass=[L,R],
                       old=[(s.start,s.end,s.text) for s in prior],
                       new=[(s.start,s.end,s.text)for s in result])

def enhance_091(raw, scores, options, speech=(), decoder=None, *, clear_gaps=None, rescues=(), gap_ms=15000):
    """091: filter first, retry unsplit cues only, then split; never re-merge siblings."""
    clean=[];log=[]
    for i,(x,p) in enumerate(zip(raw,scores,strict=True)):
        if not p<.30 or not x.text.strip():continue
        if decoder is not None:
            v,why=local_retry(x.text,p,x.end-x.start,lambda view:decoder(i,x,view))
            if why['reason']:log.append(dict(index=i,initial=x.text,result=v,**why))
            x=Segment(x.start,x.end,v)
        clean.append(x)
    cap=options.max_duration_ms
    seq=enforce_segment_timeline(clean,None)
    out=[];buf=[]
    for x in seq:
        if cap and cap>0 and x.end-x.start>cap:
            out.extend(merge_segments(buf,options));buf=[]
            proposed=_smart_assign(x,speech,clear_gaps,gap_ms,cap) if clear_gaps else None
            if proposed is None:
                out.extend(_smart_split(x.start,x.end,x.text,cap,speech))
            else:
                parts,why=proposed
                out.extend(parts);log.append(why)
        else:buf.append(x)
    out.extend(merge_segments(buf,options))
    if clear_gaps is not None:
        out,events=_smart_project(out,speech,clear_gaps,gap_ms)
        log.extend(events)
    if rescues:
        out,events=_smart_insert(out,rescues)
        log.extend(events)
    # 108: optional offline P0 review. No callback means unchanged 105 output.
    evidence=getattr(options,'p0_evidence',None)
    # 110. A read-only second pass over ORIGINAL 105 text, never 109-rewritten text.
    lookup=getattr(options,'name_lock_evidence',None)
    if lookup is not None:
        import hashlib,re
        def lock_name(x,packet):
            if packet is None:return x,'unchanged'
            token,group,p=packet
            r=p['role'];src=p['src'];dst=r['dst'];a=p['a'];b=p['b'];s=x.text
            if group!=p['group'] or not r['locked'] or src in r['veto']:return x,'scope'
            if hashlib.sha256(s.encode()).hexdigest()!=p['bodyhash']:return x,'stale'
            if min(len(src),len(dst))<2 or not 0<=a<b<=len(s) or s[a:b]!=src or s.count(src)!=1 or dst in s:return x,'span'
            if len(set(r['support'])-{token})<2 or not r['forms']:return x,'unlocked'
            vv=p['views']
            if len(vv)!=2 or {v['view']for v in vv}!={0,1} or any(v['id']!=token or not v['ns']<.1 for v in vv):return x,'audio'
            if any(f in v['ja'] for f in p['exclude']for v in vv):return x,'other-role'
            if any(v['lp']<-.85 for v in vv):return x,'weak'
            hit=sum(v['lp']>=-.80 and sum(v['ja'].count(f)for f in r['forms'])==1 for v in vv)
            proof=set(p['proof'])-{token};reason=p['why'];obs=r['aliases'].get(src,{})
            own=proof.intersection(obs.get('double',[]))
            if reason=='acoustic':ok=hit==2
            elif reason=='alias':
                ok=len(own)>=2 and (min(p['score'])>=.65 or (p['extra'] and hit>=1))
            elif reason=='alias+voice':
                ok=hit>=1 and len(own)>=1 and min(p['score'])>=.50
            elif reason=='phonetic+voice':
                ok=hit>=1 and min(p['score'])>=.60 and len(proof)>=2 and any(
                    proof.issubset(set(q['double']+q['partial'])) and set(q['double'])&proof
                    for n,q in r['aliases'].items() if n not in r['veto'])
            else:ok=False
            if not ok:return x,'insufficient'
            return Segment(x.start,x.end,s[:a]+dst+s[b:]),reason
        locked=[]
        for i,x in enumerate(out):
            replacement,why=lock_name(x,lookup(i,x))
            if why!='unchanged':log.append(dict(lock110=why,i=i,source=x.text,trial=replacement.text))
            locked.append(replacement)
        # 111: apply only a vetted decision for this exact original cue. Never chain aliases.
        recover=getattr(options,'name_repair',None)
        if recover is not None:
            for i,x in enumerate(out):
                packet=recover(i,x)
                if packet is None:continue
                token,group,stream,p=packet
                if (token,group,stream)!=(p['k'],p['group'],p['stream']):continue
                if (x.start,x.end)!=(p['start'],p['end']):continue
                if hashlib.sha256(x.text.encode()).hexdigest()!=p['body']:continue
                a,b=p['span'];s=p['src'];target=p['dst'];mode=p['mode']
                if not 0<=a<b<=len(x.text) or x.text[a:b]!=s or x.text.count(s)!=1:continue
                if not 2<=len(target)<=4 or len(set(p['proof'])-{token})<2:continue
                if mode not in ('vote','tail','short-phrase','one-glyph','trimmed-name'):continue
                if len(s)==1 and (mode not in ('one-glyph','trimmed-name') or a!=0 or not x.text.startswith(s+'也')):continue
                if target!=s and target in x.text:continue
                if not re.fullmatch('[一-龥]+',s+target):continue
                y=Segment(x.start,x.end,x.text[:a]+target+x.text[b:])
                locked[i]=y
                log.append(dict(repair111=mode,i=i,source=x.text,trial=y.text))
        return locked,log
    # 109: only an explicit, scoped audio-derived candidate may enter the 108 gate.
    audio=getattr(options,'audio_cast_evidence',None)
    if audio is not None:
        import re
        def evidence(i,x):
            packet=audio(i,x)
            if not packet:return None
            token,group,proposal=packet
            if group!=proposal['group']:return None
            r=proposal['role'];s=proposal['src'];a=proposal['a'];b=proposal['b']
            if len(s)<2 or not (0<=a<b<=len(x.text)) or x.text[a:b]!=s:return None
            if len(set(r['support'])-{token})<2 or not r['forms']:return None
            if s==r['dst'] or len(r['dst'])<2 or r['dst'] in x.text:return None
            views=proposal['views']
            if any(v['id']!=token for v in views):return None
            pat='(?:'+'|'.join(re.escape(f) for f in sorted(r['forms'],key=len,reverse=True))+')'
            return views,[('N',r['dst'],s,a,b,pat,r['dst'])],'N',[re.escape(f) for f in proposal['exclude']]
    if evidence is not None:
        import re
        proposed=[]
        for i,x in enumerate(out):
            z=evidence(i,x)
            if not z:
                proposed.append(x)
                continue
            old=x.text
            views,hits,mode,other_names=z
            why='no_pair'
            trial=old
            if len(views)==2 and {v['view'] for v in views}=={0,1}:
                why='ambiguous'
                if len(hits)==1:
                    kind,term,src,a,b,pattern,dst=hits[0]
                    why='not_armed'
                    if kind in mode and kind in ('N','K') and dst and old[a:b]==src and src and old.count(src)==1:
                        why='score'
                        if all(v['ns']<.10 and v['lp']>=-.80 for v in views):
                            why='unsupported'
                            if all(len(re.findall(pattern,v['ja']))==1 for v in views):
                                why='collision'
                                if not (kind=='N' and (len(dst)<2 or dst in old or any(re.search(rx,v['ja']) for rx in other_names for v in views))):
                                    trial=old[:a]+dst+old[b:]
                                    why='candidate'
            proposed.append(Segment(x.start,x.end,trial))
            log.append(dict(p0=why,i=i,source=old,trial=trial))
        out=proposed
    return out,log

def merge_segments(segments: list[Segment], options: SegmentMergeOptions | None = None) -> list[Segment]:
    if options is None:
        options = SegmentMergeOptions()

    segments = [s for s in segments if s.text.strip()]
    segments.sort(key=lambda s: (s.start, s.end))
    if not options.enabled:
        return segments

    merged: list[Segment] = []

    for seg in segments:
        if not merged:
            merged.append(seg)
            continue

        last = merged[-1]

        gap_ms = seg.start - last.end
        if gap_ms > options.max_gap_ms:
            merged.append(seg)
            continue

        merged_duration_ms = seg.end - last.start
        if merged_duration_ms > options.max_duration_ms:
            merged.append(seg)
            continue

        last_norm = _normalize_merge_text(last.text)
        seg_norm = _normalize_merge_text(seg.text)

        if seg_norm.startswith(last_norm):
            merged[-1] = Segment(start=last.start, end=max(last.end, seg.end), text=seg.text)
            continue

        if last_norm.startswith(seg_norm) or last_norm.endswith(seg_norm):
            merged[-1] = Segment(start=last.start, end=max(last.end, seg.end), text=last.text)
            continue

        if seg_norm.endswith(last_norm):
            merged[-1] = Segment(start=last.start, end=max(last.end, seg.end), text=seg.text)
            continue

        merged.append(seg)

    return merged

class SubWriter:
    @classmethod
    def txt(cls, segments: list[Segment], path: str):
        lines = []
        for _idx, segment in enumerate(segments):
            lines.append(f"{segment.text}\n")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(lines)

    @classmethod
    def lrc(cls, segments: list[Segment], path: str):
        lines = []
        for idx, segment in enumerate(segments):
            start_ts = cls.lrc_timestamp(segment.start)
            end_es = cls.lrc_timestamp(segment.end)
            lines.append(f"[{start_ts}]{segment.text}\n")
            if idx != len(segments) - 1:
                next_start = segments[idx + 1].start
                if next_start is not None and end_es == cls.lrc_timestamp(next_start):
                    continue
            lines.append(f"[{end_es}]\n")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(lines)

    @staticmethod
    def lrc_timestamp(ms: int) -> str:
        m = ms // 60_000
        ms = ms - m * 60_000
        s = ms // 1_000
        ms = ms - s * 1_000
        ms = ms // 10
        return f"{m:02d}:{s:02d}.{ms:02d}"

    @classmethod
    def vtt(cls, segments: list[Segment], path: str):
        lines = ["WebVTT\n\n"]
        for idx, segment in enumerate(segments):
            lines.append(f"{idx + 1}\n")
            lines.append(f"{cls.vtt_timestamp(segment.start)} --> {cls.vtt_timestamp(segment.end)}\n")
            lines.append(f"{segment.text}\n\n")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(lines)

    @classmethod
    def vtt_timestamp(cls, ms: int):
        return cls._timestamp(ms, ".")

    @classmethod
    def srt(cls, segments: list[Segment], path: str):
        lines = []
        for idx, segment in enumerate(segments):
            lines.append(f"{idx + 1}\n")
            lines.append(f"{cls.srt_timestamp(segment.start)} --> {cls.srt_timestamp(segment.end)}\n")
            lines.append(f"{segment.text}\n\n")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(lines)

    @classmethod
    def srt_timestamp(cls, ms: int):
        return cls._timestamp(ms, ",")

    @classmethod
    def _timestamp(cls, ms: int, delim: str):
        h = ms // 3600_000
        ms -= h * 3600_000
        m = ms // 60_000
        ms -= m * 60_000
        s = ms // 1_000
        ms -= s * 1_000
        return f"{h:02d}:{m:02d}:{s:02d}{delim}{ms:03d}"
