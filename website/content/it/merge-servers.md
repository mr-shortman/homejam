---
title: Unire due server
description: Importa la libreria di un altro server Homejam con account, playlist e cronologia.
also: unire librerie, trasferire libreria, fondere server, importare libreria
source: 9039267427cd
---
Due server Homejam diventano uno solo, con account, brani, playlist, brani che ti piacciono e cronologia. Quello che c’è già resta e quello che hanno in comune compare una volta sola. L’altro server rimane invariato.

## Come funziona {#steps}
::also codice di trasferimento, inviare libreria, ricevere libreria

Entrambi i server devono avere una versione recente. Quella di chi riceve deve essere almeno pari a quella di chi invia. Il server che invia deve poter raggiungere l’indirizzo di quello che riceve. Non serve che valga anche il contrario. Così un server di casa può inviare la libreria a uno su internet.

1. Sul server che **riceve** apri [[Settings → Admin → Music → Library of another server]], premi [[Take over a library]] (importa una libreria) e copia il codice. Vale 24 ore.
2. Sul server che **invia** incolla il codice nello stesso punto e premi [[Send this library]] (invia questa libreria).
3. Il server che riceve confronta le due librerie e mostra cosa succederà. Controlla il riepilogo (vedi sotto).
4. Premi [[Merge now]] (unisci ora).

Nel frattempo puoi usare entrambi i server e chiudere la pagina. Se cade la connessione, il trasferimento richiederà solo più tempo. La libreria cambia tutta in una volta alla fine. Prima, il server salva il database in `data/backups/before-transfer.db`.

## Cosa decidi tu {#choices}
::also abbinare account, audio migliore, playlist con lo stesso nome

- **Account.** Scegli a chi abbinare ciascun utente, se creare un account o escluderlo. I nuovi account conservano la password e non sono mai amministratori.
- **Brani che qui hanno un’altra fonte.** Puoi importare l’audio lossless, tenere quello locale o conservarli entrambi.
- **Playlist con lo stesso nome.** Puoi unirle o tenerle separate.

## Se il trasferimento si ferma {#retry}
::also trasferimento interrotto, riprova, limite proxy, riprendere, spazio insufficiente, brani mancanti

Leggi il messaggio su entrambi i server. Se cade la connessione o il disco si riempie, il trasferimento riprende da solo appena risolvi il problema. I server aggiornati inviano i file grandi in parti da 4 MB. Il proxy di chi riceve deve accettare richieste di almeno 5 MB senza chiedere un altro accesso.

Per gli altri errori, risolvi la causa e premi [[Try again]] (riprova) sul server che invia, se il pulsante è disponibile. Puoi riutilizzare il codice finché è valido e il trasferimento non viene annullato. I brani che si trovano solo sui [nodi](nodes#space) vengono presi da lì. Se un nodo di questi non è raggiungibile, il trasferimento aspetta. Per proseguire senza i suoi brani, rimuovi il nodo sul server che invia. I singoli brani illeggibili vengono saltati. Controlla il registro del mittente e ripeti il trasferimento dopo aver riparato il file.

## Cosa resta escluso {#not-included}
::also cosa manca dopo l’unione

Sessioni, token API, casse, bridge, analizzatori, nodi, `cookies.txt`, elenco delle importazioni, code e radio.

Puoi ripetere l’operazione più avanti. Verranno importate solo le novità, senza creare doppioni.
