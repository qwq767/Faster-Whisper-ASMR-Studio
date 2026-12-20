from api097 import *
import re,unicodedata
def terms(s):
 parts=re.findall('[一-龥々]{2,}|[ァ-ヺー]{2,}',s)
 return {a for a in parts if len(a)<=5 and s.count(a)==1 and not re.search('主人|先生|前輩|先輩|自分|本当|一緒|今日|明日|大好|一番|大丈夫|気持|身体|全部|大変|皆様|奥様|勇者|姉様|兄様|王子|社長|彼女|以上|相手|結婚|最初|最後|大事|一人|二人|達人|旦那|人間|女神|世界|名前|馬鹿|勝手|格好|チン|マンコ|エッチ|オナ|ザコ|ダメ|イッ|イク|キス|ゴム|イチャ|アニメ|メイド|オタク|サービス|ホテル|プレイ|ペロ|オモチャ',a)}
def good(vs):
 if len(vs)!=2 or not all(a['ns']<.10 and a['lp']>=-.80 for a in vs):return set()
 return terms(vs[0]['ja'])&terms(vs[1]['ja'])
def vocal(term):
 if not re.fullmatch('[ァ-ヺー]{2,5}',term):return False
 return 'ッ' not in term and not re.search('([ァ-ヺ])\\1',term)
def build(data,selected,views,solo=False):
 # Only MP3 source, never votes from extracted validation clips.
 scope=lambda x:x['stream'] if solo else x['group']
 index=collections.defaultdict(lambda:collections.defaultdict(list))
 for k,u in selected.items():
  x=data[k]
  if x['split']!='mp3':continue
  for word in sorted(good(views[k])):
   index[scope(x)][word].append(k)
 def votes(keys):
  return collections.Counter(selected[k]['src'] for k in keys)
 tables={}
 for code,byja in index.items():
  unique={}
  for word,ks in byja.items():
   support=[]
   for k in ks:
    x=data[k]
    if all(data[j]['stream']!=x['stream'] or abs(data[j]['start']-x['start'])>=3500 for j in support):support.append(k)
   if len(support)>=2:unique[word]=support
  roles=[]
  for word,keys in sorted(unique.items(),key=lambda t:(-len(t[1]),t[0])):
   if len(keys)<3:continue
   freq=votes(keys)
   # Prefer a shared written form seen in both languages, else a clear Chinese mode.
   top=freq.most_common()
   if word in freq:dst=word
   elif top[0][1]>=2 and (len(top)==1 or top[0][1]>top[1][1]):dst=top[0][0]
   else:continue
   if any(q['dst']==dst for q in roles):continue
   roles.append(dict(anchor=word,dst=dst,forms=[word],support=keys,cn=dict(freq)))
  for word,keys in unique.items():
   if not vocal(word) or any(word in r['forms'] for r in roles):continue
   matches=[r for r in roles if len(r['support'])>=4 and set(r['cn'])&set(votes(keys)) and not vocal(r['anchor']) and abs(len(word.replace('ー',''))-len(r['anchor']))<=1]
   if len(matches)==1 and len(votes(keys))>=2:
    hit=matches[0];hit['forms'].append(word);hit['support']=sorted(set(hit['support']+keys));hit['cn']=dict(votes(hit['support']))
  if roles:tables[code]=roles
 return tables
