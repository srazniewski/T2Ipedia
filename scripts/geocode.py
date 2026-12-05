"""Naive, cached Wikipedia/Wikidata geolocation. No paid API or API key.

Direct title resolution, then item coordinates, then an associated place
(birthplace, headquarters, location, administrative area, country).
Unresolved labels inherit the nearest geolocated discovery ancestor, explicitly
tagged as context positions rather than claimed entity locations.
"""
import json,re,time,urllib.request,urllib.parse,concurrent.futures,collections,sys
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
STATE=Path(sys.argv[1]) if len(sys.argv)>1 else HERE.parent/'work/infographic_queue_crawl/state.json'
CACHE=HERE/'.cache/geocoding';CACHE.mkdir(parents=True,exist_ok=True)
UA='VLMpedia/0.1 (research atlas; https://github.com/srazniewski/VLMpedia)'
def request(base,args,key):
    dest=CACHE/(key+'.json')
    if dest.exists():return json.loads(dest.read_text(encoding='utf-8'))
    url=base+'?'+urllib.parse.urlencode(args)
    for attempt in range(3):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':UA})
            with urllib.request.urlopen(req,timeout=60) as r:data=json.load(r)
            if 'error' in data:raise ValueError(str(data['error']))
            dest.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');return data
        except Exception as e:
            if attempt==2:print('GEOCODER WARNING',key,str(e),flush=True);return {}
            time.sleep(2+attempt*2)
def query_title(name):
    name=re.sub(r'^(?:the|a|an)\s+','',name,flags=re.I)
    name=re.sub(r'[|\[\]{}<>#\n\r]',' ',name).strip()
    return name[:180]
state=json.loads(STATE.read_text(encoding='utf-8'));nodes=state['nodes'][:100]
titles=list(dict.fromkeys(query_title(n['name']) for n in nodes));matched={};items={}
def wiki_batch(pair):
    i,batch=pair
    data=request('https://en.wikipedia.org/w/api.php',{'action':'query','format':'json','titles':'|'.join(batch),'redirects':1,'prop':'coordinates|pageprops','coprimary':'primary','colimit':'max'},f'wiki_{i:03d}')
    q=data.get('query',{});redirect={v['from']:v['to'] for k in ['normalized','redirects'] for v in q.get(k,[])}
    pages={v['title']:v for v in q.get('pages',{}).values() if 'missing' not in v and 'invalid' not in v}
    out={}
    for title in batch:
        resolved=title;seen=set()
        while resolved in redirect and resolved not in seen:seen.add(resolved);resolved=redirect[resolved]
        if resolved in pages:out[title]=pages[resolved]
    print('Wikipedia titles',i,len(out),'/',len(batch),flush=True);return out
batches=[titles[i:i+40] for i in range(0,len(titles),40)]
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    for result in pool.map(wiki_batch,enumerate(batches)):matched.update(result)
qids=list(dict.fromkeys(p.get('pageprops',{}).get('wikibase_item') for p in matched.values() if p.get('pageprops',{}).get('wikibase_item')))
def wd_batch(pair):
    i,batch=pair
    import hashlib
    key='items_'+hashlib.sha256('|'.join(batch).encode()).hexdigest()[:16]
    data=request('https://www.wikidata.org/w/api.php',{'action':'wbgetentities','format':'json','ids':'|'.join(batch),'props':'claims|labels','languages':'en'},key)
    print('Wikidata batch',i,len(batch),flush=True);return data.get('entities',{})
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    for result in pool.map(wd_batch,enumerate([qids[i:i+40] for i in range(0,len(qids),40)])):items.update(result)
def values(item,prop):
    return [c['mainsnak']['datavalue']['value'] for c in item.get('claims',{}).get(prop,[]) if c.get('rank')!='deprecated' and 'datavalue' in c.get('mainsnak',{})]
def coord(item):
    for c in values(item,'P625'):
        if isinstance(c,dict) and c.get('globe','').endswith('/Q2') and -90<=c.get('latitude',999)<=90 and -180<=c.get('longitude',999)<=180:return [c['latitude'],c['longitude']]
    return None
props=[('P19','birthplace'),('P159','headquarters'),('P276','associated place'),('P131','administrative area'),('P17','country'),('P740','foundation place'),('P495','country of origin'),('P36','capital')]
related={}
for qid,item in items.items():
    if coord(item):continue
    for prop,label in props:
        for value in values(item,prop):
            if isinstance(value,dict) and value.get('id'):related[value['id']]=None
missing=[q for q in related if q not in items]
def wd_related(pair):
    i,batch=pair
    import hashlib
    key='related_'+hashlib.sha256('|'.join(batch).encode()).hexdigest()[:16]
    return request('https://www.wikidata.org/w/api.php',{'action':'wbgetentities','format':'json','ids':'|'.join(batch),'props':'claims|labels','languages':'en'},key).get('entities',{})
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    for result in pool.map(wd_related,enumerate([missing[i:i+40] for i in range(0,len(missing),40)])):items.update(result)
out={}
for n in nodes:
    page=matched.get(query_title(n['name']),{});qid=page.get('pageprops',{}).get('wikibase_item');item=items.get(qid,{})
    if 'disambiguation' in page.get('pageprops',{}):continue
    pos=coord(item)
    if not pos and page.get('coordinates'):c=page['coordinates'][0];pos=[c['lat'],c['lon']]
    if pos:out[n['id']]={'lat':pos[0],'lon':pos[1],'kind':'direct','label':page.get('title',n['name']),'source':'https://www.wikidata.org/wiki/'+qid if qid else 'https://en.wikipedia.org/wiki/'+urllib.parse.quote(page.get('title','')),'method':'Wikipedia title match; coordinate location'};continue
    for prop,label in props:
        found=False
        for v in values(item,prop):
            target=items.get(v.get('id'),{}) if isinstance(v,dict) else {};pos=coord(target)
            if not pos:continue
            name=target.get('labels',{}).get('en',{}).get('value',v['id'])
            out[n['id']]={'lat':pos[0],'lon':pos[1],'kind':'associated','label':name,'source':'https://www.wikidata.org/wiki/'+qid,'method':label+' of '+page.get('title',n['name'])};found=True;break
        if found:break
# Root resolves normally. The hardcoded final fallback is explicitly a seed
# context coordinate, never represented as a successful geocoding result.
out.setdefault('q0000',{'lat':48.8567,'lon':2.3522,'kind':'context','label':'Paris (seed context)','source':'https://en.wikipedia.org/wiki/Paris','method':'seed-context fallback'})
byid={n['id']:n for n in nodes}
for n in sorted(nodes,key=lambda x:x['depth']):
    if n['id'] in out:continue
    ancestor=n.get('first_parent') or 'q0000';g=out.get(ancestor,out['q0000']);origin=g.get('contextEntity',ancestor)
    out[n['id']]={**g,'kind':'context','label':byid.get(origin,byid['q0000'])['name'],'method':'discovery-context fallback; entity location unresolved','contextEntity':origin}
target=HERE/'data/geolocations.json';target.parent.mkdir(exist_ok=True)
target.write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
summary=dict(collections.Counter(g['kind'] for g in out.values()))
print('GEOLOCATION COMPLETE',json.dumps(summary),flush=True)
