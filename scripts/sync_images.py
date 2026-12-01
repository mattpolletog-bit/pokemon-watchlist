"""Synchronise exact card identities; never guess a variant."""
import io, json, re, sys, unicodedata, time
from urllib.error import HTTPError, URLError
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'images'
OUT.mkdir(exist_ok=True)
def get(url):
    if not url.startswith('https://'): raise ValueError('HTTPS required')
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent':'PokemonWatchlist/3.0 (personal card catalogue)'}), timeout=15) as r:
                raw = r.read(12_000_001)
            if len(raw)>12_000_000: raise ValueError('File too large')
            return raw
        except (HTTPError, URLError, TimeoutError) as e:
            if isinstance(e, HTTPError) and e.code not in (429, 500, 502, 503, 504): raise
            if attempt == 2: raise
            time.sleep(1.5 * (attempt+1))
results = {}
old = json.loads((OUT/'manifest.json').read_text(encoding='utf-8')) if (OUT/'manifest.json').exists() else {}
def normalize(s):
    n = ''.join(ch for ch in unicodedata.normalize('NFKD',s).casefold() if ch.isalnum())
    return n.replace('mega','m').replace('originel','originel')
failed = False
for card in json.loads((ROOT/'cards.json').read_text(encoding='utf-8')):
    cid, lang, variant = (card[k] for k in ('id','lang','variant'))
    key = f'{lang}-{cid}-{variant}'
    if not re.fullmatch(r'[a-zA-Z0-9_.-]+',key): raise ValueError(key)
    target = OUT / f'{key}.webp'
    if target.exists() and old.get(key,{}).get('status','').startswith('downloaded'):
        results[key]=old[key]
        continue
    urls = []
    # Query the exact French wiki card and its canonical image, not a generic search image.
    if lang == 'fr' and variant == 'standard' and card.get('wiki'):
        try:
            wiki = card['wiki']
            query = {'action':'query','format':'json','formatversion':'2','prop':'images','imlimit':'max','titles':wiki['page'],'redirects':'1'}
            page = json.loads(get('https://www.pokepedia.fr/api.php?'+urlencode(query)))['query']['pages'][0]
            filename = wiki['file'].split(':',1)[1]
            matches = [im['title'] for im in page.get('images',[]) if im['title'].split(':',1)[-1] == filename]
            if not matches: raise ValueError('Exact scan not listed on '+wiki['page'])
            query = {'action':'query','format':'json','formatversion':'2','prop':'imageinfo','iiprop':'url','titles':matches[0]}
            info = json.loads(get('https://www.pokepedia.fr/api.php?'+urlencode(query)))['query']['pages'][0]
            urls.append((info['imageinfo'][0]['url'],'pokepedia_exact_file'))
        except Exception as e: print(key,'Pokepedia:',e,flush=True)
    if variant == 'standard' and not urls:
        try:
            data = json.loads(get(f'https://api.tcgdex.net/v2/{lang}/cards/{cid}'))
            if data.get('id') != cid or normalize(data.get('name','')) != normalize(card['name']):
                raise ValueError('Identity mismatch: '+str(data.get('id'))+' '+str(data.get('name')))
            if data.get('image'):
                urls.append((data['image']+'/high.webp','tcgdex'))
                urls.append((data['image']+'/low.webp','tcgdex'))
        except Exception as e: print(key,'API:',e,flush=True)
    urls += [(u,'manual_verified_source') for u in card.get('verified_fallbacks',[])]
    for url, source in urls:
        try:
            raw = get(url)
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                w,h=im.size
                if w<200 or h<280 or not .63 < w/h < .80: raise ValueError('Unexpected card format')
                tmp=target.with_suffix('.tmp')
                im.convert('RGB').save(tmp,format='WEBP',quality=94)
                tmp.replace(target)
            results[key]={'file':str(target.relative_to(ROOT)),'source':source,'url':url,'status':'downloaded_identity_matched' if source=='tcgdex' else 'downloaded_manual_source','visual_check':'not_inspected','identity_check':'exact_card_page_and_filename' if source=='pokepedia_exact_file' else 'api_id_and_name' if source=='tcgdex' else 'manual_source'}
            print('OK', key, url)
            break
        except Exception as e: print(key,url,e)
    else:
        failed=True
        results[key]={'status':'missing_or_unverified','cached_file_exists':target.exists(),'candidates':card.get('fallbacks',[])}
        print('Manual review required:',key)
(OUT/'manifest.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
# Native GitHub preview: README renders images without a web host.
lines = ['# Pokémon Watchlist', '', 'Catalogue personnel · scores provisoires · tirages exacts non publiés.', '', '## Catalogue', '', '| Carte | Illustration | Préférence | Cotation indicative | Scores (impression / beauté / demande / PSA 10) |', '|---|---|---|---|---|']
for card in json.loads((ROOT/'cards.json').read_text(encoding='utf-8')):
    key = '-'.join(card[k] for k in ('lang','id','variant'))
    item = results[key]
    source = next((s['url'] for s in card.get('sources',[]) if s['label']=='Poképédia'),None)
    label = card['name']+' · '+card['number']
    picture = f'<img src="images/{key}.webp" width="160" alt="{label}">' if item['status'].startswith('downloaded') else 'Scan en attente'
    if source: picture += f' · [Fiche source]({source})'
    p = card.get('price',{})
    price = str(p.get('eur'))+' € ('+str(p.get('date'))+', non revérifié)' if p.get('eur') is not None else 'À vérifier'
    scores = ' / '.join(str(card.get('scores',{}).get(k) if card.get('scores',{}).get(k) is not None else '—') for k in ('print','art','demand','grading'))
    preference = card.get('preference','À découvrir')
    lines.append(f'| **{label}** | {picture} | {preference} | {price} | {scores} |')
lines += ['', '## Fichiers', '', '- [Guide du projet](GUIDE.md)', '- [Données](cards.json)', '- [Rapport des scans](images/manifest.json)', '- [Interface HTML](index.html) (code sur GitHub ; aperçu HTML via serveur local ou Pages).', '', 'Les illustrations appartiennent à leurs ayants droit.']
(ROOT/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
sys.exit(1 if failed else 0)
