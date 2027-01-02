---
title: Importare ed esportare
description: Porta musica, playlist e cronologia in un altro Homejam o in un'altra app, oppure prendile da lì.
also: importare, esportare, salvare i miei dati, passare a un'altra app, trasferire playlist, file homejam, m3u, csv, rekordbox, itunes, last.fm, listenbrainz, google takeout
source: 429fd9fd8583
---
[[Settings → Import and export]] nel browser o nell'app desktop. Ognuno può farlo con i propri dati. Per un server intero ci sono [unire due server](merge-servers) e il [backup](backup).

## Importare un file {#import}
::also importare playlist, importare m3u, importare csv, dati di spotify, takeout youtube music, libreria itunes, importare rekordbox, importare scrobble, tunemymusic, soundiiz

1. [[Choose a file]]. Homejam capisce da solo di che file si tratta.
2. Spunta quello che vuoi. Per ogni playlist vedi quante canzoni hai già.
3. [[Import]].

Le canzoni già in libreria finiscono subito nelle loro playlist. Le altre vengono cercate su YouTube Music e tu [controlli i risultati](spotify#review) prima che venga scaricato qualcosa. Poi vanno al loro posto tra le altre.

| Da | File | Cosa porta |
|---|---|---|
| Homejam | `.homejam` | Tutto, anche le canzoni stesse se l'esportazione le contiene |
| Spotify | l'archivio ZIP con [i tuoi dati](https://www.spotify.com/account/privacy/) o un CSV di [Exportify](https://exportify.net) | Playlist, brani preferiti, preferiti, cronologia |
| YouTube Music | l'archivio ZIP di [Google Takeout](https://takeout.google.com). Per la cronologia scegli JSON | Playlist, raccolta, cronologia. Queste canzoni non vanno cercate |
| Altri servizi | CSV di TuneMyMusic o Soundiiz | Playlist, brani preferiti |
| iTunes, Apple Music, rekordbox | il file XML della libreria | Playlist, le canzoni della libreria |
| Last.fm, ListenBrainz | CSV o `.scrobbler.log`, l'esportazione ZIP di ListenBrainz | Cronologia |
| Lettori | M3U, XSPF, JSPF | Playlist |

Funziona anche un archivio ZIP con più file di questo tipo.

:::note Cosa serve per la cronologia
Gli ascolti di canzoni della tua libreria entrano nella tua cronologia. Importa di nuovo il file quando ne hai di più: niente viene contato due volte.
:::

**Le playlist con lo stesso nome** ricevono le nuove canzoni. Se preferisci averne una seconda, scegli [[Make new ones]].

## La tua cronologia di Spotify {#history}
::also cronologia spotify, cronologia di ascolto, cronologia estesa, consigli migliori, endsong, streaming history json

Così Homejam impara che cosa ti piace. Contano anche le canzoni che non hai: per queste non viene scaricato nulla, ma i tuoi [mix e suggerimenti](explore#lists) migliorano.

1. Apri [la pagina della privacy di Spotify](https://www.spotify.com/account/privacy/) e richiedi la **cronologia di streaming estesa**. Contiene tutto quello che hai ascoltato e richiede fino a 30 giorni. I dati dell'account arrivano prima, ma coprono solo l'ultimo anno.
2. Spotify ti manda un'e-mail con un archivio ZIP. Non estrarlo.
3. Importalo come descritto sopra e lascia la spunta su [[What you heard]].
4. Scegli [[See your mixes]].

Altre cronologie, per esempio di Last.fm, funzionano allo stesso modo. Homejam ricorda solo quante volte hai ascoltato una canzone in un certo mese. Nessun altro lo vede. Per cancellarla apri [[Settings → Privacy]] e usa [[Heard in other apps]].

## Esportare {#export}
::also esportare la libreria, esportare playlist, scaricare playlist con le canzoni, chiavetta usb, software dj, serato, traktor, inviare a last.fm

1. Scegli il formato.
2. Spunta le playlist e tutto quello che deve stare nel file.
3. [[Export]]. Il browser scarica il file.

| Formato | Per |
|---|---|
| Homejam | Un altro Homejam, o come copia personale di tutto. [Il formato è aperto](https://github.com/mr-shortman/homejam/blob/main/docs/homejam-format.md) |
| M3U, XSPF | VLC, autoradio e altri lettori |
| CSV | TuneMyMusic, Soundiiz, fogli di calcolo |
| JSPF, ListenBrainz | Playlist e cronologia per ListenBrainz |
| rekordbox, iTunes | Software per DJ, Musica sul Mac |
| Last.fm, Scrobbler | Cronologia come tabella o come `.scrobbler.log` |

### Con o senza le canzoni {#audio}
::also esportare con audio, esportare file mp3, esportare flac, canzoni mancanti dopo l'importazione

- [[Without]]: un file piccolo. Un altro Homejam scarica di nuovo le canzoni. Quelle [caricate](own-files) da qualcuno esistono solo su questo server, perciò lì vengono cercate su YouTube Music.
- [[AAC, small]] e [[Best quality]]: le canzoni sono in un archivio ZIP, con titolo, artista e copertina per gli altri programmi. Possono essere molti gigabyte.

Per rekordbox e iTunes indica anche la [[Folder on your computer]] in cui estrarrai l'archivio. Questi programmi cercano lì le canzoni.

Le canzoni che gli altri tengono [private](private) non sono mai nel tuo file.
