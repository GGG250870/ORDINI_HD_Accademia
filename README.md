# Ordini HD · Accademia Savona

Catalogo HDNails con ricerca, categorie, preferiti, carrello, scheda cliente e riordino. Gli ordini si preparano per WhatsApp, email, stampa/PDF e CSV Danea. Il bonus resta il **10% in prodotto**, senza sconto sul totale.

## Catalogo e prezzi

`prodotti.json` contiene i dati verificati sulle schede ufficiali di hdnails.it. Il CSV Commerce e i riferimenti storici servono a mantenere gli identificativi già presenti nei carrelli, nei preferiti e nelle esportazioni. Non sovrascrivono i prezzi verificati. Le schede che richiedono opzioni restano da configurare; i prodotti esauriti non possono essere aggiunti all'ordine.

Il controllo automatico è previsto alle 06:00 italiane e può essere avviato anche dal pannello Actions. Qualunque variazione del catalogo, compresi prezzi e disponibilità, aggiorna la versione dell'app. L'estrazione controlla anche gli URL storici per includere le novità assenti dalla sitemap. Errori di rete e diminuzioni superiori al 15% bloccano la pubblicazione.

Per aggiornare manualmente dalla cartella del progetto:

```sh
python -m pip install -r requirements-scraper.txt
python scripts/scrape_hdnails.py
python scripts/update_app_catalog.py
```

Senza connessione l'app mostra la copia salvata, indicandola nella pagina. I dati cliente e il carrello restano sul dispositivo.

## Verifiche

```sh
python -m unittest discover -s tests -v
node --test tests/catalog.test.cjs
python -m http.server 8766
```

Le prove coprono prezzi ufficiali, conservazione dei codici, cataloghi incompleti, sitemap con immagini, disponibilità e aggiornamenti dovuti ai soli prezzi. Per la verifica visiva aprire `http://localhost:8766` da computer e telefono.

## Grafica

`restyle.css` definisce i colori avorio, carbone e ottone, la griglia adattiva e gli stati dei controlli, sopra i fogli precedenti. Nessuna dipendenza esterna per font o icone. I vecchi indirizzi HTML aprono la versione attuale; i dati locali vengono conservati.
