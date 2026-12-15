# Buzzer Quiz Online — server multi-stanza

Versione per il market: molte partite contemporanee, nessuna dipendenza
dal PC di Leo. Logica di gioco identica alla versione PC approvata
(giudizio unanime, tadà a chi fa punto, delusione agli altri,
Nuovo gioco / Riprendi, colore unico, Prossimo round bloccato).

- `server.py` — server Python 3, **solo libreria standard**, nessuna
  dipendenza da installare. Porta dalla variabile `PORT` (default 8765),
  bind `0.0.0.0`.
- Chi crea la partita sceglie il nome (solo maiuscole e numeri, 3–16
  caratteri, unico tra le stanze attive: se occupato, "Nome già preso,
  scegline un altro"). Gli altri entrano con quel nome.
- Stanze isolate tra loro; stanze inattive da più di 2 ore cancellate
  (`ROOM_TTL_SECONDS`). Massimo 8 giocatori per stanza (uno per colore),
  limite stanze `MAX_ROOMS` (default 1000), limiti su input e tentativi.
- Stato solo in memoria: se il server si riavvia, le partite in corso si
  perdono. Per un buzzer va bene; un database servirà solo se vorremo
  classifiche permanenti o account.
- Endpoint utili: `/healthz` (controllo salute), `/manifest.webmanifest`
  e `/sw.js` (PWA per l'app Android TWA), `/privacy`,
  `/.well-known/assetlinks.json` (verifica app Android; contenuto dalla
  variabile `ASSETLINKS_JSON` o dal file `assetlinks.json`).

Prova locale: `python3 server.py` poi apri http://127.0.0.1:8765

## Stato: LIVE su Render (15 dicembre 2026)

- Indirizzo pubblico: **https://leokenchannel-app-1.onrender.com**
- Repository: https://github.com/LeokenChannel/buzzer-quiz
  (ogni push su `main` ridistribuisce da solo su Render)
- Verificati live il 15 dicembre 2026: `/` (pagina gioco),
  `/healthz` (ok), `/privacy`, `/manifest.webmanifest`,
  `/icon-192.png`. `/.well-known/assetlinks.json` risponde `[]`:
  va riempito con le impronte SHA-256 dopo la build Android
  (vedi `android/README-ANDROID.md`).
- Prova reale riuscita: Leo da PC e telefono, partita creata e
  ingresso con nome, buzz e giudizio "Risposta esatta" funzionanti.
- Piano Free: dopo 15 minuti senza traffico il servizio si
  addormenta e la prima apertura impiega circa un minuto.

## Hosting in uso: Render Free (dal 15 dicembre 2026)

Verificato a dicembre 2026: il piano Free di Render dà un web service
con 512 MB di RAM e 750 ore di istanza al mese per workspace, senza
carta di credito. **Limite onesto**: dopo 15 minuti senza traffico il
servizio si addormenta e al primo accesso impiega circa un minuto a
risvegliarsi (nel frattempo chi apre vede una pagina di attesa).
Durante una partita il traffico è continuo, quindi non si addormenta
mai a metà gioco; il risveglio si paga solo alla prima apertura dopo
una pausa. Le 750 ore coprono un servizio sempre sveglio per un mese
intero (744 ore), quindi volendo si può tenere sveglio con un ping
periodico a `/healthz`, ma consuma le ore gratuite: da valutare solo
se il risveglio darà fastidio ai tester.

Quando l'app sarà pubblica e usata, il passo giusto è il piano a
pagamento più piccolo di Render (circa 7 dollari/mese, da riverificare
al momento) che elimina l'addormentamento, oppure un VPS economico.

Alternative verificate a dicembre 2026, in breve: Railway ha un piano
Free con 5 dollari di uso al mese ma si addormenta dopo 5–10 minuti;
Fly.io dà 5 dollari/mese di credito solo con carta registrata;
Koyeb free chiede la carta con pre-autorizzazione; PythonAnywhere free
va rinnovato ogni mese e non è adatto a questo server. Per partire
senza carta e senza costi, Render è la scelta più pulita.

## Deploy su Render, passo passo

1. Crea un repository GitHub (anche privato) e carica **il contenuto di
   questa cartella** (server.py, icone, Procfile, render.yaml,
   requirements.txt). Non caricare chiavi di firma Android.
2. Su render.com crea l'account (gratis, nessuna carta per il piano Free).
3. **New → Web Service**, collega il repository GitHub.
4. Render legge `render.yaml` da solo. Se chiede a mano: Runtime
   **Python 3**, Build Command `pip install -r requirements.txt`,
   Start Command `python server.py`, piano **Free**,
   Health Check Path `/healthz`.
5. Deploy fatto il 15 dicembre 2026: l'indirizzo pubblico è
   `https://leokenchannel-app-1.onrender.com` (nome servizio ereditato dal
   primo tentativo; funziona uguale). Lo usano sia il browser sia
   l'app Android.
6. Prova: apri l'indirizzo, crea una partita, entra da un altro
   telefono con lo stesso nome partita.

Ogni aggiornamento: modifichi il codice, lo carichi su GitHub, Render
ridistribuisce da solo. L'app Android (TWA) mostra sempre il sito
aggiornato, quindi per le modifiche di gioco non serve ripubblicare
sul Play Store.

## Variabili d'ambiente (facoltative)

- `PORT` — la imposta l'hosting.
- `ROOM_TTL_SECONDS` — inattività prima di cancellare una stanza (7200).
- `MAX_ROOMS` — stanze contemporanee massime (1000).
- `ASSETLINKS_JSON` — contenuto di `/.well-known/assetlinks.json` per
  la verifica dell'app Android (vedi `android/README-ANDROID.md`).
