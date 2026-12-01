"""Resolve French cards against TCGdex's catalogue, cache scans and market identifiers."""
import json, io, re, time, unicodedata, datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode, quote
from urllib.error import HTTPError, URLError
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'images'; OUT.mkdir(exist_ok=True)
API='https://api.tcgdex.net/v2/fr/'
def read(p,default):
    try:return json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError):return default
def write(p,obj):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(p)
def get(url,limit=45000000):
    if not url.startswith('https://'):raise ValueError('HTTPS only')
    for attempt in range(2):
        try:
            with urlopen(Request(url,headers={'User-Agent':'PokemonWatchlist/4.0 (personal catalogue)'}),timeout=15) as r:
                body=r.read(limit+1)
                if len(body)>limit:raise ValueError('Response too large')
                return body
        except (HTTPError,URLError,TimeoutError) as e:
            if isinstance(e,HTTPError) and e.code not in (429,500,502,503,504):raise
            if attempt==1:raise
            time.sleep(2)
def js(url):return json.loads(get(url))
def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(x)).casefold() if c.isalnum()).replace('mega','m').replace('brillant','brillant')
def local(x):
    return re.sub(r'^(MEP|SVP|WP)\s*','',str(x),flags=re.I).lstrip('0').upper()
def sid(cid):return cid.rsplit('-',1)[0]
def cardkey(c):return '-'.join(c[k] for k in ('lang','id','variant'))
def number(c):return local(str(c['number']).split('/')[0])
def denom(c):
    m=re.search(r'/\s*(\d+)$',str(c['number']));return int(m[1]) if m else None
def similar(a,b):
    return norm(a)==norm(b)
def setnorm(s):
    return norm(re.sub(r'^(Écarlate et Violet|Épée et Bouclier|Soleil et Lune|Noir et Blanc|XY|Méga-Évolution)\s+','',str(s),flags=re.I))
cards=read(ROOT/'cards.json',[]); old=read(OUT/'manifest.json',{})
resolved=read(ROOT/'resolved-cards.json',{}); index=read(ROOT/'catalogue-index.json',{})
try:
    full=js(API+'cards'); sets=js(API+'sets')
    if not isinstance(full,list) or len(full)<10000 or not isinstance(sets,list):raise ValueError('Incomplete catalogue')
    index={'cards':full,'sets':sets}
    # Avoid publishing the full provider catalogue: cache only during this job.
except Exception as e:
    print('Catalogue API unavailable:',e,flush=True)
full=index.get('cards',[]); sets=index.get('sets',[])
byid={x['id']:x for x in full if x.get('id')}
setmap={x['id']:x for x in sets if x.get('id')}
byname={}
for x in full:
    byname.setdefault(norm(x.get('name','')),[]).append(x)
def expected_set(c):
    return str(c.get('set',''))
def plausible_set(c,x):
    info=setmap.get(sid(x['id']),{})
    if not info:return False
    if denom(c) is not None and info.get('cardCount',{}).get('official')!=denom(c):
        return False
    return True
def same_set(c,x):
    info=setmap.get(sid(x['id']),{})
    return bool(info and setnorm(info.get('name',''))==setnorm(expected_set(c)))
def candidates(c):
    nums=number(c); name=c['name']; cid=c.get('api_id') or c['id']
    if name=='À confirmer' or nums in ('À CONFIRMER',''):return []
    # Exact name, collector number, and matching set (or an unambiguous exact name/number/denominator).
    pool=[x for x in byname.get(norm(name),[]) if local(x.get('localId',''))==nums and plausible_set(c,x)]
    exact=[x for x in pool if x['id']==cid or same_set(c,x)]
    if len(exact)==1:return exact
    if len(exact)>1:return exact
    if denom(c) is not None and len(pool)==1 and not (c['id'].startswith('cel25-') or c.get('market_pdf',{}).get('origin','').startswith("McDonald's")):
        return pool
    return pool if len(pool)>1 else []
def wiki_url(c):
    wiki=c.get('wiki')
    if not wiki:return None
    q={'action':'query','format':'json','formatversion':'2','prop':'images','imlimit':'max','titles':wiki['page'],'redirects':'1'}
    page=js('https://www.pokepedia.fr/api.php?'+urlencode(q))['query']['pages'][0]
    want=wiki['file'].split(':',1)[1]
    matches=[im['title'] for im in page.get('images',[]) if im['title'].split(':',1)[-1]==want]
    if len(matches)!=1:return None
    q={'action':'query','format':'json','formatversion':'2','prop':'imageinfo','iiprop':'url','titles':matches[0]}
    return js('https://www.pokepedia.fr/api.php?'+urlencode(q))['query']['pages'][0]['imageinfo'][0]['url']
def store(key,url):
    with Image.open(io.BytesIO(get(url,12000000))) as im:
        im.load();w,h=im.size
        if w<200 or h<280 or not .63<w/h<.80:raise ValueError('Not a card scan')
        target=OUT/(key+'.webp');tmp=target.with_suffix('.tmp')
        im.convert('RGB').save(tmp,format='WEBP',quality=92);tmp.replace(target)
def work(c):
    k=cardkey(c); cached=old.get(k,{}); prior=resolved.get(k,{})
    if not re.fullmatch(r'[A-Za-z0-9_.-]+',k):return k,{'status':'invalid_key'},prior
    if c['lang']!='fr':return k,{'status':'unsupported_language'},prior
    has=(OUT/(k+'.webp')).exists() and cached.get('status','').startswith('downloaded')
    if has and prior.get('api_id') and prior.get('cardmarket_id'):return k,cached,prior
    matches=candidates(c); detail=None; meta=prior.copy()
    # Direct API lookup is permitted for a concrete id when catalogue retrieval failed.
    ids=[matches[0]['id']] if len(matches)==1 else []
    if not full and not c['id'].startswith(('inventory-','pdf-')):
        ids=[c.get('api_id') or c['id']]
        if '-GG' in c['id']:ids.insert(0,c['id'].replace('swsh12.5-','swsh12.5gg-'))
    for cid in dict.fromkeys(ids):
        try:
            d=js(API+'cards/'+quote(cid,safe=''))
            if d.get('id')!=cid or not similar(d.get('name',''),c['name']) or local(d.get('localId',''))!=number(c):continue
            if denom(c) is not None and d.get('set',{}).get('cardCount',{}).get('official') not in (None,denom(c)):continue
            if c['variant']=='holo' and not d.get('variants',{}).get('holo'):continue
            if c['variant'] not in ('standard','holo'):continue
            detail=d;cm=d.get('pricing',{}).get('cardmarket') or {}
            meta={'api_id':cid,'name':d['name'],'local_id':d.get('localId'),'set':d.get('set',{}).get('name'),'set_id':d.get('set',{}).get('id'),'cardmarket_id':cm.get('idProduct'),'artist':d.get('illustrator'),'rarity':d.get('rarity'),'variants':d.get('variants',{}),'checked_at':datetime.date.today().isoformat(),'match':'exact name and number; catalogue set check'}
            break
        except Exception as e: print(k,'detail:',e,flush=True)
    if has:return k,cached,meta
    urls=[]
    if detail and detail.get('image','').startswith('https://assets.tcgdex.net/fr/'):
        base=detail['image'];urls.extend([(base+'/high.webp','tcgdex_fr'),(base+'/low.webp','tcgdex_fr')])
    if c['variant']=='standard' and c.get('wiki'):
        try:
            u=wiki_url(c)
            if u:urls.append((u,'pokepedia_exact_file'))
        except Exception as e:print(k,'wiki:',e,flush=True)
    for u,source in urls:
        try:
            store(k,u);print('OK',k,flush=True)
            return k,{'status':'downloaded_identity_matched','file':'images/'+k+'.webp','source':source,'url':u,'visual_check':'not_inspected','variant_note':'Illustration de référence, finition physique non démontrée'},meta
        except Exception as e:print(k,'image:',e,flush=True)
    reason='ambiguous_reference' if len(matches)>1 else 'no_matching_reference' if not detail and not urls else 'image_unavailable'
    return k,{'status':'missing_or_unverified','reason':reason,'candidates':[{'id':x['id'],'name':x['name'],'set':setmap.get(sid(x['id']),{}).get('name')} for x in matches[:12]]},meta
# Limit parallel requests, retain every success and report failures, no guessing.
results={}; metaout={}
with ThreadPoolExecutor(max_workers=4) as pool:
    for k,item,meta in pool.map(work,cards):
        results[k]=item
        if meta:metaout[k]=meta
        if len(results)%20==0:
            write(OUT/'manifest.json',{**old,**results});write(ROOT/'resolved-cards.json',{**resolved,**metaout})
write(OUT/'manifest.json',results);write(ROOT/'resolved-cards.json',metaout)
print('Scans:',sum(x['status'].startswith('downloaded') for x in results.values()),'/',len(results),flush=True)
print('Resolved IDs:',len(metaout),'Cardmarket IDs:',sum(bool(x.get('cardmarket_id')) for x in metaout.values()),flush=True)
