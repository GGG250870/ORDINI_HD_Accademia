#!/usr/bin/env python3
# trigger workflow: 2026-08-07
import csv, hashlib, json, os, re, time, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

BASE='https://www.hdnails.it/'
SITEMAP=urljoin(BASE,'sitemap.xml')
OUT_JSON=os.getenv('OUT_JSON','prodotti.json')
OUT_CSV=os.getenv('OUT_CSV','prodotti.csv')
MAX_WORKERS=int(os.getenv('MAX_WORKERS','10'))
TIMEOUT=int(os.getenv('TIMEOUT','30'))
S=requests.Session()
S.headers.update({'User-Agent':'Mozilla/5.0 (compatible; AccademiaSavonaCatalogBot/1.0; +https://github.com/GGG250870/ORDINI_HD_Accademia)','Accept-Language':'it-IT,it;q=0.9,en;q=0.6'})
SKIP=('/blog','/privacy','/termini','/spedizioni','/professionisti','/account','/academy','/formazione','/centro-estetico','/schede-tecniche','/contatti')
EXCLUDE_TERMS=('epilazione laser','laser epilazione','epilazione','laser a diodo','diodo laser')

def excluded_product(*values):
    text=' '.join(clean(v).lower() for v in values if v)
    return any(term in text for term in EXCLUDE_TERMS)

def get(url,retries=3):
    err=None
    for i in range(retries):
        try:
            r=S.get(url,timeout=TIMEOUT,allow_redirects=True); r.raise_for_status(); return r
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code in (404,410):raise
            err=e; time.sleep(1.2*(i+1))
        except Exception as e:
            err=e; time.sleep(1.2*(i+1))
    raise err

def sitemap_urls(url,seen=None):
    seen=seen or set()
    if url in seen:return []
    seen.add(url); root=ET.fromstring(get(url).content)
    tag=root.tag.rsplit('}',1)[-1]
    # Solo loc della sitemap, non image:loc (fotografie binarie).
    locs=[child.text.strip() for entry in root for child in entry if child.tag == root.tag.replace(tag, 'loc') and child.text]
    if tag=='sitemapindex':
        out=[]
        for loc in locs: out.extend(sitemap_urls(loc,seen))
        return out
    return locs

def clean(v): return re.sub(r'\s+',' ',str(v or '')).strip()
def txt(n): return n.get_text(' ',strip=True) if n else ''
def meta(soup,key,attr='property'):
    e=soup.find('meta',attrs={attr:key}); return clean(e.get('content')) if e and e.get('content') else ''

def price(v):
    if v is None:return None
    m=re.search(r'\d[\d\s.,]*',clean(v).replace('€','').replace('EUR',''))
    if not m:return None
    n=m.group(0).replace(' ','')
    if ',' in n and '.' in n:
        n=n.replace('.','').replace(',','.') if n.rfind(',')>n.rfind('.') else n.replace(',','')
    elif ',' in n:n=n.replace('.','').replace(',','.')
    try:return float(Decimal(n))
    except (InvalidOperation,ValueError):return None

def money(n):
    if n is None:return ''
    return f'{n:,.2f}'.replace(',','X').replace('.',',').replace('X','.')+' €'

def flatten(x):
    if isinstance(x,list):
        for y in x: yield from flatten(y)
    elif isinstance(x,dict):
        for field in ('@graph', 'mainEntity'):
            if field in x: yield from flatten(x[field])
        yield x

def jsonld_product(soup):
    for sc in soup.find_all('script',attrs={'type':re.compile('ld\\+json',re.I)}):
        raw=sc.string or sc.get_text()
        if not raw.strip():continue
        try:data=json.loads(raw)
        except Exception:continue
        for o in flatten(data):
            typ=o.get('@type'); types=typ if isinstance(typ,list) else [typ]
            if any(str(t).lower()=='product' for t in types if t):return o
    return None

def category(soup,name):
    crumbs=[]
    for sel in ('.breadcrumbs li','.breadcrumb li','nav.breadcrumb a',"[aria-label='breadcrumb'] a"):
        crumbs=[clean(txt(e)) for e in soup.select(sel) if clean(txt(e))]
        if crumbs:break
    bad={'home','homepage','prodotti','shop',clean(name).lower()}
    vals=[c for c in crumbs if c.lower() not in bad]
    return vals[-1] if vals else 'Altri prodotti'

def parse_product(url):
    if any(x in url.lower() for x in SKIP) or excluded_product(url):return None
    try:r=get(url)
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code in (404,410):return None
        raise
    if 'text/html' not in r.headers.get('content-type',''):return None
    soup=BeautifulSoup(r.text,'lxml'); p=jsonld_product(soup)
    name=clean((p or {}).get('name')) or clean(txt(soup.select_one('h1'))) or meta(soup,'og:title')
    if not name:return None
    offers=(p or {}).get('offers') or {}
    if isinstance(offers,list):offers=offers[0] if offers else {}
    if not isinstance(offers,dict):offers={}
    pr=price(offers.get('price') or offers.get('lowPrice'))
    if pr is None:
        for sel in ("[itemprop='price']",'[data-price-type=finalPrice] .price','.special-price .price','.product-info-price .price','.price-wrapper .price','.price-box .price','.price'):
            e=soup.select_one(sel)
            if e:
                pr=price(e.get('content') or txt(e))
                if pr is not None:break
    sku=clean((p or {}).get('sku'))
    if not sku:
        for sel in ("[itemprop='sku']",'.product.attribute.sku .value','.sku .value','.product-sku'):
            e=soup.select_one(sel)
            if e:
                sku=re.sub(r'^Codice:\s*','',clean(e.get('content') or txt(e)),flags=re.I)
                if sku:break
    signal=bool(p or sku or soup.select_one(".product-info-main,[itemtype*='Product'],form[data-product-sku]"))
    if not signal or pr is None or pr <= 0:return None
    desc=clean(BeautifulSoup(str((p or {}).get('description') or ''),'lxml').get_text(' ',strip=True))
    if not desc:
        for sel in ('.product.attribute.description .value','#description','.product-description','.product-info-main .description','.woocommerce-product-details__short-description'):
            e=soup.select_one(sel)
            if e:
                desc=clean(txt(e))
                if desc:break
    cat=category(soup,name)
    if excluded_product(url,name,desc,cat):return None
    img=(p or {}).get('image') or ''
    if isinstance(img,list):img=img[0] if img else ''
    if isinstance(img,dict):img=img.get('url','')
    img=clean(img) or meta(soup,'og:image')
    if img:img=urljoin(r.url,img)
    av=clean(offers.get('availability','')).rsplit('/',1)[-1]
    av={'InStock':'Disponibile','OutOfStock':'Esaurito','PreOrder':'Preordine','BackOrder':'Ordinabile'}.get(av,av)
    if not av:
        st=soup.select_one('.stock,.availability,[class*=stock]'); av=clean(txt(st)) if st else 'Disponibile'
    if av!='Esaurito' and soup.select_one('input[name^=bundle_option], select[name^=bundle_option], select[name^=super_attribute], input[name^=super_attribute]'):
        av='Da configurare'
    canon=soup.find('link',rel='canonical'); cu=canon.get('href') if canon and canon.get('href') else r.url
    old=soup.select_one('.old-price .price,.price-box .old-price .price'); listino=price(txt(old)) if old else None
    stable=sku or cu; pid=hashlib.sha1(stable.encode()).hexdigest()[:16]
    return {'id':pid,'sku':sku or pid,'nome':name,'categoria':cat,'prezzo':round(pr,2),'prezzo_str':money(pr),'prezzo_listino':round(listino,2) if listino is not None else None,'disponibilita':av,'immagine':img,'descrizione':desc,'specifiche':'','url':cu}

def main():
    candidates=set(sitemap_urls(SITEMAP))
    # La sitemap può omettere novità: ricontrolla anche gli URL già noti all'app.
    legacy='HDNails_Catalogo_Facebook_Commerce.csv'
    if os.path.exists(legacy):
        with open(legacy,encoding='utf-8-sig',newline='') as handle:
            candidates.update(row.get('link','') for row in csv.DictReader(handle))
    if os.path.exists(OUT_JSON):
        with open(OUT_JSON,encoding='utf-8') as handle:
            candidates.update(item.get('url') or item.get('link','') for item in json.load(handle))
    if os.path.exists('catalog_patch.js'):
        with open('catalog_patch.js',encoding='utf-8') as handle:
            candidates.update(re.findall(r'https://www\.hdnails\.it/[^\s\'"<>]+',handle.read()))
    urls=sorted({u for u in candidates if urlparse(u).hostname in ('hdnails.it','www.hdnails.it') and not urlparse(u).path.startswith('/media/')})
    print('URL sitemap:',len(urls)); products=[]; failures=[]
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futs={ex.submit(parse_product,u):u for u in urls}
        for i,f in enumerate(as_completed(futs),1):
            try:
                p=f.result()
                if p:products.append(p)
            except Exception as e:
                failures.append(futs[f]); print('WARN',futs[f],e)
            if i%100==0:print('Analizzati',i,'prodotti',len(products))
    if failures:raise SystemExit(f'Estrazione incompleta: {len(failures)} URL non verificati, catalogo precedente conservato')
    dedup={}
    for p in products:
        k=(p.get('sku') or '').lower().strip() or p['url'].lower().strip()
        if k not in dedup or (not dedup[k].get('descrizione') and p.get('descrizione')):dedup[k]=p
    products=[p for p in dedup.values() if not excluded_product(p.get('url'),p.get('nome'),p.get('descrizione'),p.get('categoria'))]
    products.sort(key=lambda x:(x.get('categoria','').casefold(),x.get('nome','').casefold()))
    # Non sostituire i file validi in caso di estrazione incompleta.
    if len(products)<50:raise SystemExit('Catalogo troppo piccolo: scraping probabilmente incompleto')
    if os.path.exists(OUT_JSON):
        with open(OUT_JSON,encoding='utf-8') as previous_file: previous=json.load(previous_file)
        if len(products)<len(previous)*0.85:raise SystemExit('Catalogo incompleto: diminuzione oltre il 15%, file precedenti conservati')
    with open(OUT_JSON,'w',encoding='utf-8') as f:json.dump(products,f,ensure_ascii=False,indent=2); f.write('\n')
    fields=['id','sku','nome','categoria','prezzo','prezzo_str','prezzo_listino','disponibilita','immagine','descrizione','specifiche','url']
    with open(OUT_CSV,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';',lineterminator='\n'); w.writeheader(); w.writerows(products)
    print('Scritti',len(products),'prodotti (epilazione laser esclusa)')
    if len(products)<50:raise SystemExit('Catalogo troppo piccolo: scraping probabilmente incompleto')

if __name__=='__main__':main()
