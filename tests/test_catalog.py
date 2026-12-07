import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/'scripts'/f'{name}.py')
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result

scraper = module('scrape_hdnails')
updater = module('update_app_catalog')

class CatalogTests(unittest.TestCase):
    def test_sitemap_does_not_download_images(self):
        xml = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"><url><loc>https://www.hdnails.it/a</loc><image:image><image:loc>https://www.hdnails.it/a.jpg</image:loc></image:image></url></urlset>'
        with patch.object(scraper, 'get', return_value=SimpleNamespace(content=xml.encode())):
            self.assertEqual(scraper.sitemap_urls('https://www.hdnails.it/sitemap.xml'), ['https://www.hdnails.it/a'])

    def test_nested_product_uses_offer_instead_of_cross_sell_price(self):
        product = {'@type': 'Product', 'name': 'Prodotto prova', 'sku': 'ABC',
                   'description': 'Descrizione &amp; dettagli', 'image': '/photo.jpg',
                   'offers': {'price': '19.90', 'availability': 'https://schema.org/OutOfStock'}}
        html = '<script type="application/ld+json">'+json.dumps({'@type':'ItemPage', 'mainEntity': product})+'</script><h1>Prodotto prova</h1><span class="price">€ 99,00</span>'
        response = SimpleNamespace(text=html, headers={'content-type': 'text/html'}, url='https://www.hdnails.it/prova')
        with patch.object(scraper, 'get', return_value=response):
            result = scraper.parse_product(response.url)
        self.assertEqual(result['prezzo'], 19.9)
        self.assertEqual(result['sku'], 'ABC')
        self.assertEqual(result['disponibilita'], 'Esaurito')
        self.assertEqual(result['descrizione'], 'Descrizione & dettagli')

    def test_unverified_http_errors_abort_instead_of_removing_products(self):
        import requests
        for status in (403, 404, 410, 500):
            response = requests.Response()
            response.status_code = status
            error = requests.HTTPError(response=response)
            with patch.object(scraper, 'get', side_effect=error):
                if status in (404, 410):
                    self.assertIsNone(scraper.parse_product('https://www.hdnails.it/prova'))
                else:
                    with self.assertRaises(requests.HTTPError):
                        scraper.parse_product('https://www.hdnails.it/prova')

    def test_price_change_bumps_version_even_without_new_products(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'index.html').write_text("APP_VERSION='65'; style.css?v=65")
            (root/'sw.js').write_text("ordini-hd-accademia-v65; prodotti.json?v=65")
            (root/'catalog_patch.js').write_text("const CATALOG_PATCH_VERSION='65';")
            products = [{'id': str(i), 'nome': 'Prodotto '+str(i), 'prezzo': 10, 'url': 'https://www.hdnails.it/p-'+str(i)} for i in range(60)]
            def run():
                (root/'prodotti.json').write_text(json.dumps(products))
                with patch.object(updater, 'ROOT', root): updater.main()
                return (root/'index.html').read_text()
            self.assertIn("APP_VERSION='66'", run())
            self.assertIn("APP_VERSION='66'", run())
            products[0]['prezzo'] = 12.2
            self.assertIn("APP_VERSION='67'", run())
            products[0]['disponibilita'] = 'Esaurito'
            self.assertIn("APP_VERSION='68'", run())
            state = json.loads((root/'catalog_monitor_state.json').read_text())
            self.assertEqual(state['last_version'], 68)
            products[:] = products[:50]
            with self.assertRaises(ValueError): run()
            self.assertIn("APP_VERSION='68'", (root/'index.html').read_text())

    def test_invalid_prices_and_duplicates_rejected(self):
        base = [{'id': str(i), 'nome': 'P', 'prezzo': 10, 'url': 'https://www.hdnails.it/p-'+str(i)} for i in range(50)]
        for price in (0, -1, float('nan'), float('inf'), '12.2'):
            rows = [dict(p) for p in base]
            rows[0]['prezzo'] = price
            with self.assertRaises(ValueError): updater.validate(rows)
        base[-1]['url'] = base[0]['url']
        with self.assertRaises(ValueError): updater.validate(base)

if __name__ == '__main__': unittest.main()
