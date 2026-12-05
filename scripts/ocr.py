"""Locate existing named-entity mentions with local RapidOCR; no paid API.

Each OCR region has a detected quadrilateral. Name spans within a region use
proportional text extents, so frames are explicitly approximate. Text matches
are normalized; OCR-only typo tolerance is bounded and does not merge entities.
"""
from pathlib import Path
import os,sys,json,re,unicodedata,difflib,collections,time,concurrent.futures,threading
HERE=Path(__file__).resolve().parents[1]
TOOLS=HERE/'.cache/ocr-tools'
if TOOLS.exists():sys.path.insert(0,str(TOOLS))
os.environ.setdefault('OMP_NUM_THREADS','2')
from PIL import Image,ImageFont
from rapidocr_onnxruntime import RapidOCR
LAB=Path(sys.argv[1]) if len(sys.argv)>1 else HERE.parent/'work/infographic_queue_crawl'
OUT=HERE/'.cache/ocr';OUT.mkdir(parents=True,exist_ok=True)
state=json.loads((LAB/'state.json').read_text(encoding='utf-8'));nodes=state['nodes'][:100];ids={n['id'] for n in nodes}
if '--tail' in sys.argv:nodes=nodes[65:]
mentions=collections.defaultdict(list)
for m in state['mentions']:
    if m['source'] in ids and m['target'] in ids and m['source']!=m['target']:mentions[m['source']].append(m)
def norm_map(s):
    chars=[];indices=[]
    for i,c in enumerate(s):
        for char in unicodedata.normalize('NFKD',c).casefold():
            if unicodedata.combining(char):continue
            if char.isalnum():chars.append(char);indices.append(i)
            elif chars and chars[-1]!=' ':chars.append(' ');indices.append(i)
    if chars and chars[-1]==' ':chars.pop();indices.pop()
    return ''.join(chars),indices
def norm(s):return norm_map(s)[0]
def span(text,name):
    hay,indices=norm_map(text);needle=norm(name)
    needles=[needle]
    short=re.sub(r'^(?:the|le|la|les|l)\s+','',needle)
    if short!=needle and len(short)>3:needles.append(short)
    for query in needles:
        m=re.search(r'(?<!\w)'+re.escape(query)+r'(?!\w)',hay)
        if m:return indices[m.start()],indices[m.end()-1]+1,'normalized OCR match'
    # Long-token-only OCR tolerance; no broad prefix or short-name matching.
    for query in needles:
        if len(query)<7:continue
        tokens=list(re.finditer(r'\S+',hay));count=len(query.split())
        for i in range(len(tokens)-count+1):
            a=tokens[i].start();b=tokens[i+count-1].end();candidate=hay[a:b]
            if abs(len(candidate)-len(query))>2:continue
            ratio=difflib.SequenceMatcher(None,query,candidate).ratio()
            if ratio>=.89:return indices[a],indices[b-1]+1,'approximate OCR spelling match'
    return None
try:font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',40)
except OSError:font=ImageFont.load_default()
local=threading.local()
def engine():
    if not hasattr(local,'ocr'):
        local.ocr=RapidOCR(det_limit_side_len=1800,det_limit_type='max',intra_op_num_threads=2,inter_op_num_threads=1)
    return local.ocr
def work(n):
    ident=n['id'];p=LAB/(ident+'.png');dest=OUT/(ident+'.json')
    if dest.exists() or not p.exists():return
    start=time.time();width,height=Image.open(p).size
    try:result,timing=engine()(str(p))
    except Exception as e:print(json.dumps({'id':ident,'error':str(e)}),flush=True);return
    lines=[]
    for item in result or []:
        quad,text,score=item[:3];xs=[float(v[0]) for v in quad];ys=[float(v[1]) for v in quad]
        lines.append({'text':text,'confidence':float(score),'x':min(xs),'y':min(ys),'w':max(xs)-min(xs),'h':max(ys)-min(ys)})
    boxes=[]
    for mention in mentions[ident]:
        for line in lines:
            match=span(line['text'],mention['literal_name'])
            if not match:continue
            a,b,method=match;text=line['text'];total=max(1,font.getlength(text));left=font.getlength(text[:a])/total;right=font.getlength(text[:b])/total
            x=max(0,line['x']+line['w']*left-2);y=max(0,line['y']-2);w=min(width-x,line['w']*(right-left)+4);h=min(height-y,line['h']+4)
            box={'target':mention['target'],'name':mention['literal_name'],'x':round(100*x/width,4),'y':round(100*y/height,4),'w':round(100*w/width,4),'h':round(100*h/height,4),'method':method,'ocrText':text}
            if not any(v['target']==box['target'] and abs(v['x']-box['x'])<.2 and abs(v['y']-box['y'])<.2 for v in boxes):boxes.append(box)
    # Prefer the longer overlapping name, so nested frames remain clickable.
    kept=[]
    for box in sorted(boxes,key=lambda b:-len(b['name'])):
        if any(abs(box['y']-b['y'])<.4 and box['x']>=b['x']-.1 and box['x']+box['w']<=b['x']+b['w']+.1 for b in kept):continue
        kept.append(box)
    dest.write_text(json.dumps({'id':ident,'width':width,'height':height,'method':'RapidOCR local ONNX text detection and recognition; approximate name subregions','lines':lines,'boxes':kept},ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'id':ident,'regions':len(lines),'hotspots':len(kept),'elapsed':round(time.time()-start,1)}),flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(work,nodes))
print('OCR COMPLETE',flush=True)
