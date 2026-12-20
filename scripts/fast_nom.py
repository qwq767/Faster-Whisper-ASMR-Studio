"""Chinese hypotheses only. Never use source paths, reference transcripts, or a per-work lexicon."""
from api097 import *
import re
def derive(rows,ner):
 keep={}
 raw=collections.defaultdict(list)
 for p in ner:
  src=p['src']
  x=rows[p['k']];s=x['text'];a=p['a'];b=p['b']
  assert s[a:b]==src
  if not 2<=len(src)<=4 or min(p['score'])<.45 or max(p['score'])<.58:continue
  if x['prob']>=.30 or (x['voiced']is not None and x['voiced']<240) or not 250<=x['end']-x['start']<28000:continue
  if re.search('大人|勇者|老师|先生|主人|师父|师傅|爸爸|妈妈|爷爷|奶奶|哥哥|弟弟|妹妹|姐姐|宝宝|宝贝|公主|殿下|前辈|神主|魔王|同学|宅男|阿宅|孙子|达令|女仆|队长|欧派|小穴|阴蒂|肉棒|乳头|胸部|勃起|精液|双手|肚子|高潮|雄伟|舒畅|余韵|余力|余裕|力道|王道|三明治|小孩|亲爱|大家|开始|结束|自己|我|你|他|她|那里|这里|那个|这个',src):continue
  if re.search('大人$|师$|老师$|先生$|君$|酱$|同学$|小姐$|大哥$',src):continue
  if re.search('爱理不理|景点|机场|旅行|地名|出版社|公司|商标|歌曲|电影|杂志|车站|爱理没理|不爱理',s):continue
  if s.count(src)!=1 or (a and s[a-1] in '玛马茱朱尤露茉维薇阿艾伊欧利塞')or (b<len(s)and s[b] in '丝莎娜亚娅雅安斯兰特贝尔克拉德莉琳奈市站街县村路牌镇店'):continue
  raw[p['k']].append(p)
 for k,h in raw.items():
  if len(h)==1:keep[k]=h[0]
 return keep
