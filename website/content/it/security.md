---
title: Sicurezza
description: Come viene protetto il server e cosa spetta a te.
also: sicuro, hacker, esposizione a internet, protezione, privacy
source: f299bd128511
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
::also telemetria, tracciamento, chi vede i miei dati, privacy, cosa vede google, suggerimenti spotify, gestore nodo

Homejam non raccoglie dati di telemetria. I servizi musicali esterni vedono l’indirizzo IP da cui parte la richiesta, che può essere quello del server o di un [nodo](nodes#loading). Homejam non invia il tuo nome utente.

| Servizio | Quando | Cosa |
|---|---|---|
| YouTube, YouTube Music | Ricerche, download, radio, Esplora e novità | Termini di ricerca, ID di brani e artisti. Per Esplora anche i titoli dei tuoi file condivisi e dei brani delle [cronologie importate](import-export#history) |
| SoundCloud | Ricerca, link e riproduzione | Termini di ricerca e link ai brani |
| Spotify | Importazione di playlist, radio, Esplora e artisti simili | ID di playlist, brani o artisti, titoli e nomi degli artisti. Spotify fornisce suggerimenti, mai l’audio |
| MusicBrainz, Cover Art Archive | CD, ricerca di una registrazione | ID del disco, ISRC, titolo e artista o ID della pubblicazione |

Per disattivare i suggerimenti di Spotify, lascia vuoto [`SPOTIFY_SEARCH_QUERY_HASH`](configuration#sources). Le importazioni continuano a funzionare.

I [backup sui nodi](backup#nodes) sono cifrati. Chi gestisce un nodo vede le ricerche e i download che gli vengono assegnati, può ascoltare le [copie riproducibili](nodes#copies) e vede l’indirizzo IP degli ascoltatori per lo [streaming diretto](nodes#delivery). Abilita solo le attività che vuoi affidare a quella persona.
