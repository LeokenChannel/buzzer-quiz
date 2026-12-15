# Checklist pubblicazione Google Play — Buzzer Quiz

## Costi certi
- [ ] Account sviluppatore Google Play Console: **25 dollari una
      tantum** (carta a nome proprio, niente prepagate), verifica
      d'identità e verifica del telefono Android.
- [ ] Hosting server: **0 euro** per partire (Render Free, con
      addormentamento dopo 15 minuti di inattività). A regime valutare
      piano a pagamento circa 7 dollari/mese o VPS economico.
- [ ] App gratuita, niente acquisti in-app nella prima versione.

## Prima di iniziare (decisioni di Leo)
- [ ] Confermare nome app: **Buzzer Quiz**
- [ ] Confermare package id: **it.leokenchannel.buzzerquiz**
      (dopo la pubblicazione non si cambia più)
- [ ] Email di supporto da mostrare in scheda e privacy
- [ ] Reclutare **12 tester** veri con telefono Android (amici +
      community LeokenChannel): servono per il test chiuso obbligatorio

## Passi tecnici
- [ ] Deploy server su Render (vedi `../README.md`), indirizzo HTTPS attivo
- [ ] Prova completa da browser su 3 telefoni fuori casa
- [ ] Build Android con Bubblewrap (vedi `../android/README-ANDROID.md`),
      chiave di firma conservata in posto sicuro, mai su GitHub/Drive
- [ ] assetlinks.json con impronta chiave upload sul server
- [ ] Caricamento AAB su Play Console (test interno prima)
- [ ] assetlinks.json aggiornato con anche l'impronta della chiave di
      firma app di Play; app si apre senza barra browser

## Scheda e dichiarazioni Play Console
- [x] Titolo, descrizioni, icona 512, grafica 1024×500 e 3 screenshot
      pronti in questa cartella (bozza in `scheda-store.md`); resta
      solo caricarli su Play Console
- [ ] Privacy policy pubblica su URL (server: `/privacy`) con email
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
