---
title: Unire due server
description: Importa la libreria di un altro server Homejam con account, playlist e cronologia.
also: unire librerie, trasferire libreria, fondere server, importare libreria
source: d57b3c8f9023
---
Due server Homejam diventano uno solo, con account, brani, playlist, brani che ti piacciono e cronologia. Quello che c’è già resta e quello che hanno in comune compare una volta sola. L’altro server rimane invariato.

## Come funziona {#steps}
::also codice di trasferimento, inviare libreria, ricevere libreria

Entrambi i server devono avere una versione recente. Quella di chi riceve deve essere almeno pari a quella di chi invia. Il server che invia deve poter raggiungere l’indirizzo di quello che riceve. Non serve che valga anche il contrario. Così un server di casa può inviare la libreria a uno su internet.

1. Sul server che **riceve** apri [[Settings → Admin → Library of another server]], premi [[Take over a library]] (importa una libreria) e copia il codice. Vale 24 ore.
2. Sul server che **invia** incollalo nello stesso punto.
3. Il server che riceve confronta le due librerie e mostra cosa succederà. Controlla il riepilogo (vedi sotto).
4. Premi [[Merge now]] (unisci ora).

Nel frattempo puoi usare entrambi i server e chiudere la pagina. Se cade la connessione, il trasferimento richiederà solo più tempo. La libreria cambia tutta in una volta alla fine. Prima, il server salva il database in `data/backups/before-transfer.db`.

## Cosa decidi tu {#choices}
::also abbinare account, audio migliore, playlist con lo stesso nome

- **Account.** Scegli a chi abbinare ciascun utente, se creare un account o escluderlo. I nuovi account conservano la password e non sono mai amministratori.
- **Brani che qui hanno un’altra fonte.** Puoi importare l’audio lossless, tenere quello locale o conservarli entrambi.
- **Playlist con lo stesso nome.** Puoi unirle o tenerle separate.

## Cosa resta escluso {#not-included}
::also cosa manca dopo l’unione

Sessioni, token API, casse, bridge, analizzatori, `cookies.txt`, elenco delle importazioni, code e radio.

Puoi ripetere l’operazione più avanti. Verranno importate solo le novità, senza creare doppioni.
