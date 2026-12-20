"""Generate extra NER candidates using only recurring Chinese hypotheses in the current anonymous batch."""
from fast_nom import *
from pypinyin import lazy_pinyin
from functools import lru_cache
@lru_cache(maxsize=25000)
def syllable(c):
 return lazy_pinyin(c,strict=False)[0]
def pron(text):return tuple(syllable(c)for c in text)
def forbidden(s,a,b):
 return bool(re.search('爱理不理|不爱理|爱理没理|不想理|不愿理|理不理|玛莉|机场|商标|景点|旅行|车站|店名|地址|歌名|名字叫做|出版社|公司|片名|电影|杂志|地名|名叫|品牌',s) or (a and s[a-1]in '玛马茱朱尤露茉维薇阿艾伊欧利塞') or (b<len(s)and s[b]in '丝莎娜亚娅雅安斯兰特贝尔克拉德莉琳奈市站街县村路牌镇店'))
def extra(rows,raw,base):
 confident=derive(rows,raw);cnt=collections.Counter((rows[k]['group'],v['src'])for k,v in confident.items()if rows[k]['split']=='mp3')
 vocab=collections.defaultdict(set)
 for (g,s),n in cnt.items():
  if n>=2:vocab[g].add(pron(s))
 result={}
 for k,x in rows.items():
  if k in base or k in confident or x['prob']>=.30 or (x['voiced']is not None and x['voiced']<240) or not 250<=x['end']-x['start']<28000:continue
  group=x['group'];p=vocab[group];s=x['text'];hits=[]
  if not p:continue
  for a,c in enumerate(s):
   for n in sorted({len(z) for z in p}):
    b=a+n;src=s[a:b]
    if b>len(s) or not re.fullmatch('[一-龥]+',src) or pron(src) not in p:continue
    if forbidden(s,a,b)or s.count(src)>1 or re.search('我|你|她|他|这个|大家|那个|自己|不是|有点|已经|一点',src):continue
    hits.append(dict(k=k,a=a,b=b,src=src,score=[0,0],homophone=True))
  if len(hits)==1:result[k]=hits[0]
 return result
