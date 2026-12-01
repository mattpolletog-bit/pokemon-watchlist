"""Daily Cardmarket guide: one bulk download, match only verified product IDs."""
import datetime, json
from pathlib import Path
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]
URL='https://downloads.s3.cardmarket.com/productCatalog/priceGuide/price_guide_6.json'
def read(p,default):
    try:return json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError):return default
def write(p,x):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(p)
with urlopen(Request(URL,headers={'User-Agent':'PokemonWatchlist/4.0'}),timeout=60) as r:
    raw=json.load(r)
rows=raw.get('priceGuides')
if not isinstance(rows,list) or len(rows)<10000:raise ValueError('Incomplete Cardmarket price guide')
byid={str(x['idProduct']):x for x in rows if x.get('idProduct')}
resolved=read(ROOT/'resolved-cards.json',{})
cards=read(ROOT/'cards.json',[])
previous=read(ROOT/'market-live.json',{}).get('cards',{})
date=raw.get('createdAt') or raw.get('date')
retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat()
def numeric(x):return x if isinstance(x,(int,float)) and not isinstance(x,bool) and x>=0 else None
out={}
for c in cards:
    k='-'.join(c[x] for x in ('lang','id','variant'));m=resolved.get(k,{})
    pid=m.get('cardmarket_id'); row=byid.get(str(pid))
    # Do not silently use generic/normal quotes as a specific reverse, stamp or vintage edition.
    if not row or c['variant']!='standard' or c['id'].startswith(('base','cel25-')) or '1re Édition' in c.get('rarity',''):
        if k in previous:out[k]=previous[k]
        continue
    values={f:numeric(row.get(f)) for f in ('low','avg','trend','avg1','avg7','avg30','low-holo','avg-holo','trend-holo','avg1-holo','avg7-holo','avg30-holo')}
    if not any(v is not None for v in values.values()):continue
    out[k]={'provider':'Cardmarket official price guide','product_id':pid,'currency':'EUR','source_date':date,'retrieved_at':retrieved,'scope':'EU · langues et états non filtrés · finition selon champs fournisseur','metrics':values}
write(ROOT/'market-live.json',{'source':URL,'source_date':date,'retrieved_at':retrieved,'cards':out})
print('Price coverage:',len(out),'/',len(cards))
