import ast,types,collections,hashlib,json,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
Segment=collections.namedtuple('Segment','start end text')
opt=types.SimpleNamespace(enabled=True,max_duration_ms=20000,max_gap_ms=2000)
def api(p):
 q=ast.parse(p.read_text('utf-8-sig'))
 body=[n for n in q.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and (n.name in ('SubWriter','merge_segments','enforce_segment_timeline','_normalize_merge_text','_max_segment_end','enhance_091','incomplete_reason','local_retry')or n.name.startswith('_smart_'))]
 ns=dict(Segment=Segment,SegmentMergeOptions=types.SimpleNamespace)
 exec(compile(ast.Module(body=body,type_ignores=[]),str(p),'exec'),ns)
 return types.SimpleNamespace(**ns)
def post(m,seq):
 fix=m.enforce_segment_timeline
 return fix(m.merge_segments(fix(seq,20000),opt),20000)
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_bytes(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False).encode())
