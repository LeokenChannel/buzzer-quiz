# Checklist pubblicazione Google Play — Buzzer Quiz

## Prossimi passi con Leo (aggiornato 21 dicembre 2026)

Già fatti: account GitHub collegato, repository
LeokenChannel/buzzer-quiz, server LIVE su Render
(https://leokenchannel-app-1.onrender.com), prova reale PC+telefono riuscita,
nome app e package confermati, grafiche store pronte, privacy
pubblica su https://leokenchannel-app-1.onrender.com/privacy,
email di supporto confermata da Leo il 21 dicembre 2026: leoken.channel@gmail.com,
build Android riuscita il 21 dicembre 2026 (AAB+APK generati sul PC di Leo,
progetto C:\Users\leoga\buzzer-quiz-android, chiave di firma fuori da Drive),
assetlinks.json con impronta chiave upload preparato.

Resta a Leo, un passo alla volta con Muse che guida:
1. [x] Email di supporto confermata da Leo il 21 dicembre 2026:
       leoken.channel@gmail.com (inserita in scheda store, privacy policy e
       pagina /privacy del server).
2. [x] Build Android fatta il 21 dicembre 2026 sul PC di Leo
       (Node v22.18.0, JDK Temurin 17, Bubblewrap 1.28.1):
       app-release-bundle.aab e app-release-signed.apk generati,
       progetto in C:\Users\leoga\buzzer-quiz-android, chiave di
       firma fuori da Drive; custodirla in un posto sicuro con backup,
       mai su GitHub o Drive condivisi.
3. [ ] Account Google Play Console: 25 dollari una tantum, verifica
       d'identità e del telefono.
4. [ ] Reclutare 12 tester Android e fare il test chiuso di 14 giorni.
5. [ ] Dopo primo caricamento Play Console: aggiungere a
       assetlinks.json l'impronta SHA-256 della chiave di firma app
       Play (quella upload è già inserita), poi produzione.

## Costi certi
- [ ] Account sviluppatore Google Play Console: **25 dollari una
      tantum** (carta a nome proprio, niente prepagate), verifica
      d'identità e verifica del telefono Android.
- [x] Hosting server: **0 euro** per partire (Render Free attivo dal
      15 dicembre 2026, con
      addormentamento dopo 15 minuti di inattività). A regime valutare
      piano a pagamento circa 7 dollari/mese o VPS economico.
- [ ] App gratuita, niente acquisti in-app nella prima versione.

## Prima di iniziare (decisioni di Leo)
- [x] Nome app confermato da Leo (14 dicembre 2026): **Buzzer Quiz**
- [x] Package id confermato da Leo (14 dicembre 2026):
      **it.leokenchannel.buzzerquiz** (dopo la pubblicazione non si cambia più)
- [x] Email di supporto confermata da Leo il 21 dicembre 2026:
      leoken.channel@gmail.com
- [ ] Reclutare **12 tester** veri con telefono Android (amici +
      community LeokenChannel): servono per il test chiuso obbligatorio

## Passi tecnici
- [x] Account GitHub di Leo collegato a Muse e repository creato:
      https://github.com/LeokenChannel/buzzer-quiz (15 dicembre 2026)
- [x] Deploy server su Render fatto e LIVE (15 dicembre 2026):
      https://leokenchannel-app-1.onrender.com — `/healthz`, `/privacy`,
      manifest e icone verificati
- [x] Prova reale PC + telefono (15 dicembre 2026): partita Leo/Franco,
      buzz, blocco degli altri e "Risposta esatta" funzionanti
- [ ] Prova completa da browser su 3 telefoni fuori casa (da fare coi tester)
- [x] Build Android con Bubblewrap fatta il 21 dicembre 2026
      (AAB+APK generati, progetto C:\Users\leoga\buzzer-quiz-android),
      chiave di firma fuori da Drive, da custodire con backup
- [x] assetlinks.json con impronta SHA-256 chiave upload preparato
      accanto a server.py e sincronizzato su Drive/GitHub
      (21 dicembre 2026); resta da verificare che Render lo pubblichi
      su `/.well-known/assetlinks.json`
- [ ] Caricamento AAB su Play Console (test interno prima)
- [ ] assetlinks.json aggiornato con anche l'impronta della chiave di
      firma app di Play; app si apre senza barra browser

## Scheda e dichiarazioni Play Console
- [x] Titolo, descrizioni, icona 512, grafica 1024×500 e 3 screenshot
      pronti in questa cartella (bozza in `scheda-store.md`); resta
      solo caricarli su Play Console
- [x] Privacy policy pubblica su URL: https://leokenchannel-app-1.onrender.com/privacy
      (verificata live; email di supporto leoken.channel@gmail.com
      confermata da Leo il 21 dicembre 2026 e aggiunta)
- [ ] Sicurezza dei dati: nessun dato raccolto/condiviso (versione attuale)
- [ ] Classificazione contenuti (questionario IARC): gioco trivia,
      nessun contenuto sensibile
- [ ] Pubblico di destinazione e dichiarazioni app (niente pubblicità,
      niente acquisti, accesso libero senza account: fornire istruzioni
      per il revisore su come creare/entrare in una partita)

## Test chiuso obbligatorio (nuovi account personali)
- [ ] Test chiuso con **almeno 12 tester iscritti per 14 giorni
      consecutivi** (regola per account personali creati dopo il
      13 novembre 2023): i tester devono restare iscritti tutto il
      periodo, chi esce e rientra fa ripartire il suo conteggio
- [ ] Raccogliere feedback, correggere, poi richiedere l'accesso alla
      produzione da Play Console

## Produzione
- [ ] Rilascio in produzione graduale, monitoraggio crash e recensioni
- [ ] Annuncio su LeokenChannel (Instagram/YouTube/Twitch)

## Dopo, in un secondo momento
- [ ] Pubblicità: valutare annunci web nel sito oppure migrazione a
      Capacitor + AdMob; aggiornare prima privacy e Sicurezza dei dati
- [ ] Eventuali suoni premium / sirene a pagamento
- [ ] Hosting a pagamento se l'uso cresce o il risveglio dà fastidio
