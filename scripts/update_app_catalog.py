#!/usr/bin/env python3
"""Pubblica ogni variazione verificata di catalogo, prezzi o disponibilità."""
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def product_key(item):
    url = item.get('url') or item.get('link') or ''
    return re.sub(r'[^a-z0-9]+', '-', re.sub(r'https?://(www\.)?hdnails\.it/?', '', url.lower())).strip('-')

def validate(products):
    if not isinstance(products, list) or len(products) < 50:
        raise ValueError('Catalogo incompleto: aggiornamento bloccato')
    keys = set()
    ids = set()
    for item in products:
        key = product_key(item)
        price = item.get('prezzo')
        if (not key or not item.get('nome') or not item.get('id') or
            not re.match(r'^https://(www\.)?hdnails\.it/', item.get('url') or item.get('link') or '') or
            not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0 or
            key in keys or item['id'] in ids):
            raise ValueError('Prodotto non valido o duplicato: ' + str(item.get('nome')))
        keys.add(key)
        ids.add(item['id'])
    return keys

def current_version():
    return int(re.search(r"APP_VERSION='(\d+)'", (ROOT/'index.html').read_text()).group(1))

def bump_files(version):
    for filename in ('index.html', 'sw.js', 'catalog_patch.js'):
        path = ROOT/filename
        text = path.read_text(encoding='utf-8')
        text = re.sub(r"(APP_VERSION|CATALOG_PATCH_VERSION)='\d+'", lambda m: m[1]+"='"+str(version)+"'", text)
        text = re.sub(r'ordini-hd-accademia-v\d+', f'ordini-hd-accademia-v{version}', text)
        text = re.sub(r'v=\d+', f'v={version}', text)
        path.write_text(text, encoding='utf-8')
    (ROOT/'.nojekyll').write_text(f'# Rebuild Pages v{version}\n', encoding='utf-8')

def main():
    products = json.loads((ROOT/'prodotti.json').read_text(encoding='utf-8'))
    keys = validate(products)
    path = ROOT/'catalog_monitor_state.json'
    state = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    previous_keys = set(state.get('known_keys', []))
    if previous_keys and len(keys) < len(previous_keys) * .85:
        raise ValueError('Riduzione catalogo oltre il 15%: verifica richiesta')
    canonical = json.dumps(sorted(products, key=product_key), sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    changed = digest != state.get('catalog_digest')
    version = current_version() + int(changed)
    now = datetime.now(timezone.utc).isoformat()
    prices = {product_key(p): p['prezzo'] for p in products}
    old_prices = state.get('prices', {})
    price_changes = [k for k in prices if k in old_prices and prices[k] != old_prices[k]]
    added = sorted(keys - previous_keys) if previous_keys else []
    removed = sorted(previous_keys - keys)
    if changed:
        bump_files(version)
    state.update(known_keys=sorted(keys), catalog_digest=digest, prices=prices,
                 last_checked=now, last_version=version, last_added=added,
                 last_removed=removed, last_price_changes=price_changes)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    news_keys=added or state.get('news_keys', [])
    news_keys=[k for k in news_keys if k in keys]
    state['news_keys']=news_keys
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    meta={'source':'https://www.hdnails.it/', 'updated_at':now,
          'products':len(products), 'version':version, 'news_keys':news_keys}
    patch_path=ROOT/'catalog_patch.js'
    source=patch_path.read_text(encoding='utf-8')
    line='const CATALOG_META='+json.dumps(meta, ensure_ascii=False, separators=(',',':'))+';'
    if re.search(r'^const CATALOG_META=.*;$',source,flags=re.MULTILINE):
        source=re.sub(r'^const CATALOG_META=.*;$',lambda _:line,source,flags=re.MULTILINE)
    else:
        source=source.replace("const CATALOG_PATCH_VERSION='"+str(version)+"';", "const CATALOG_PATCH_VERSION='"+str(version)+"';\n"+line)
    patch_path.write_text(source,encoding='utf-8')
    print(f'Prodotti: {len(products)}; aggiunti: {len(added)}; rimossi: {len(removed)}; prezzi modificati: {len(price_changes)}; versione: {version}')

if __name__ == '__main__':
    main()
