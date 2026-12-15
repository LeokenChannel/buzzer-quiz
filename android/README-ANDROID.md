# Buzzer Quiz su Google Play — strada Android

## Scelta: PWA + TWA con Bubblewrap

L'interfaccia è già una web app completa servita dal server online.
La strada più semplice e robusta per il Play Store è impacchettarla
come **Trusted Web Activity (TWA)** con **Bubblewrap** (strumento
ufficiale Google): l'app Android apre il nostro sito a tutto schermo,
senza barra del browser, con icona e nome propri.

Perché questa strada:
- Nessun codice Android da mantenere: il gioco si aggiorna sul server
  e l'app mostra sempre l'ultima versione, senza nuove revisioni Play.
- Bubblewrap attuale genera progetti con **target API 36** (Android 16),
  richiesto da Google Play per le nuove app da fine agosto 2026.
- Permessi: **nessuno** oltre alla rete gestita da Chrome. Niente
  permessi da giustificare in scheda.
- Il server serve già tutto il necessario: `manifest.webmanifest`,
  icone 192/512, service worker, `/.well-known/assetlinks.json`.

Alternative scartate per ora: WebView nativa fatta a mano (più codice,
più manutenzione, stessi limiti) e Capacitor (ottimo, ma serve un
progetto nativo completo). **Nota pubblicità**: dentro una TWA non si
può usare l'SDK AdMob nativo. Quando vorremo la pubblicità, le opzioni
saranno annunci web nel sito oppure migrazione a Capacitor con plugin
AdMob: il gioco e il server restano gli stessi, cambia solo il
contenitore. Da decidere quando arriverà quel momento, non ora.

## Dati app confermati da Leo (14 dicembre 2026)

- Nome app: **Buzzer Quiz**
- Package id confermato: **it.leokenchannel.buzzerquiz**
  (una volta pubblicato non si può più cambiare)
- Icona: `../icon-512.png` (pulsante rosso su fondo scuro, anello oro)
- Colori: sfondo/tema `#14142b`

## Cosa serve per la build

- Node.js e JDK 17 (Bubblewrap scarica da solo l'Android SDK).
- Il server online già pubblicato in HTTPS: https://leokenchannel-app-1.onrender.com
  (live dal 15 dicembre 2026, prova reale PC+telefono riuscita).
  Bubblewrap legge il manifest dal sito vero.
- Account Google Play Console di Leo (25 dollari una tantum).

Nell'ambiente in cui è stato preparato questo materiale non c'è Java,
quindi **la build non è stata eseguita qui**: i comandi sotto sono
pronti da lanciare sul PC di Leo o in un ambiente con JDK.

## Build passo passo

```bash
npm install -g @bubblewrap/cli
mkdir buzzer-quiz-android && cd buzzer-quiz-android
bubblewrap init --manifest=https://leokenchannel-app-1.onrender.com/manifest.webmanifest
```

Durante `init` conferma: nome **Buzzer Quiz**, package id
**it.leokenchannel.buzzerquiz**, display standalone, colori `#14142b`.
Bubblewrap crea `twa-manifest.json` (un modello già compilato con
l'indirizzo vero è in questa cartella: `twa-manifest.json`)
e chiede di creare la **chiave di firma**: conservala in un posto
sicuro e **non caricarla mai su GitHub o Drive condivisi**. Se la perdi,
non potrai più aggiornare l'app con la stessa identità.

```bash
bubblewrap build
```

Produce `app-release-bundle.aab` (da caricare su Play Console) e un
APK per le prove sul telefono.

## Verifica sito-app (assetlinks) — il passaggio critico

Senza questa verifica l'app si apre con la barra del browser visibile.
Il server serve già `/.well-known/assetlinks.json`, ma oggi risponde
`[]` (vuoto): va riempito con le impronte SHA-256 delle chiavi di
firma. Il file `assetlinks.json` in questa cartella è solo un modello
con segnaposto (`IMPRONTA-SHA256-...`): le impronte vere esistono solo
dopo la build Android (chiave upload) e dopo il primo caricamento su
Play Console (chiave di firma app). Finché non ci sono, l'app si
aprirebbe con la barra del browser visibile.

1. Dopo la prima build, Bubblewrap stampa l'impronta della chiave di
   upload. Mettila in `assetlinks.json` (modello in questa cartella) e
   pubblica il file sul server (variabile `ASSETLINKS_JSON` su Render,
   oppure file `assetlinks.json` accanto a `server.py`).
2. Dopo il primo caricamento su Play Console, Google rifirma l'app con
   la sua chiave: prendi anche quella impronta da
   **Play Console → Test e rilascio → Integrità app → Certificato
   chiave di firma app** e aggiungila allo stesso file. Servono
   **entrambe** le impronte.
3. Controllo: `https://leokenchannel-app-1.onrender.com/.well-known/assetlinks.json`
   deve rispondere 200 con il JSON, senza reindirizzamenti.

## Pubblicazione

Segui `../store/checklist-pubblicazione.md`: account, test chiuso con
12 tester per 14 giorni, scheda store, privacy, poi produzione.
A ogni nuovo caricamento aumenta `appVersionCode` in `twa-manifest.json`
e riesegui `bubblewrap update` + `bubblewrap build` (serve solo quando
cambia il contenitore: icona, nome, target API; il gioco si aggiorna
da solo dal server).
