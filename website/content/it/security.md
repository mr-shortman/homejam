---
title: Sicurezza
description: Come viene protetto il server e cosa spetta a te.
also: sicuro, hacker, esposizione a internet, protezione, privacy
source: 81c268b0ae2b
---
## Cosa fa Homejam da solo {#built-in}
::also forza bruta, limite richieste, protezioni, limite accessi

- **Nessuno si registra senza invito** e per il primo account serve un codice che trovi nel log.
- **I tentativi di indovinare le password** sono limitati a 5 al minuto per indirizzo e 20 errori per account in 15 minuti. Chi ha già effettuato l’accesso resta connesso.
- **HTTPS è obbligatorio.** Solo `http://localhost` funziona senza.
- **Solo chi ha effettuato l’accesso riceve l’audio.** Gli ospiti di una festa possono cercare brani e metterli in coda, ma non ricevono audio.
- **Il container** non ha privilegi di amministratore e non può modificare i file del programma.

## Cosa fare per proteggere il server {#checklist}
::also lista di controllo, buone pratiche, mettere in sicurezza, server pubblico

- Per l’amministratore scegli una password che non usi altrove.
- Dai un account solo a persone di cui ti fidi. Tutti possono modificare i brani condivisi e occupare spazio su disco.
- Se usi un dominio tuo, apri solo le porte 80 e 443, mai la 8000.
- [Aggiorna](updates) regolarmente Homejam, il sistema e Docker.
- Conserva un [backup](backup) su un altro computer.
- Tieni privati `.env`, la cartella dei dati, i log e i backup. Contengono chiavi e cookie.
- Quando finisce una [festa](party) con un link pubblico, chiudila anche nell’app.

## Quali dati escono dal server {#outgoing}
::also telemetria, tracciamento, dati inviati, chi vede i miei dati, privacy, cosa vede google

Homejam non usa telemetria e non ha account su servizi esterni. Il server comunica con l’esterno solo in questi casi.

| Destinatario | Quando | Cosa riceve |
|---|---|---|
| YouTube, YouTube Music | Ricerca, download, radio, nuove uscite | Termini di ricerca e ID dei brani, dall’indirizzo del server |
| SoundCloud | Quando cerchi lì o incolli un link | Gli stessi dati |
| Spotify | Importazione tramite link | L’indirizzo della playlist |
| MusicBrainz, Cover Art Archive | CD, «Find recording» (cerca registrazione) | ID del disco, ISRC o titolo e artista |

Questi servizi vedono solo il server, senza nomi né account Homejam che ti identifichino. Homejam non invia mai di propria iniziativa i titoli dei file privati.
