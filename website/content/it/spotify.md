---
title: Importare le playlist di Spotify
description: Homejam cerca i brani su YouTube Music e tu controlli che siano quelli giusti.
also: importare da spotify, passare da spotify, trasferire playlist, brani che mi piacciono spotify, csv
source: f0ae9eb69fec
---
Homejam non prende l’audio da Spotify. Legge l’elenco dei brani e li cerca uno per uno su YouTube Music.

Il server può chiedere suggerimenti a Spotify anche per la [radio](radio), [Esplora](explore) e gli [artisti simili](search#albums). Non serve accedere a Spotify né importare una playlist.

## Con un link {#link}
::also playlist pubblica, link artista, condividere link

1. In Spotify scegli Condividi → Copia link alla playlist. La playlist deve essere pubblica.
2. Incolla il link nella ricerca di Homejam e avvia l’importazione.
3. Aspetta che finisca la ricerca di tutti i brani. Ci vogliono circa tre secondi a brano. Nel frattempo puoi chiudere la pagina.
4. Controlla le corrispondenze (vedi sotto) e avvia l’importazione dei brani.

Con un link puoi importare al massimo **500 brani**. Per playlist più lunghe o private e per i «Brani che ti piacciono» usa un file CSV.

## Con un file CSV {#csv}
::also playlist privata, brani che mi piacciono, exportify, più di 500 brani spotify, esportare

1. Apri [Exportify](https://exportify.net) nel browser, accedi a Spotify ed esporta la playlist. Otterrai un file `.csv`.
2. In Homejam scegli [[Library → New → Import from another app]], poi [[Choose a file]].

Con un file non ci sono limiti al numero di brani e conservi le date in cui li hai aggiunti. Va bene qualsiasi CSV con le colonne per titolo e artista. I brani già in libreria sono subito nella playlist, gli altri dopo il tuo controllo.

**Tutto in una volta:** chiedi a Spotify [i tuoi dati](https://www.spotify.com/account/privacy/). L’archivio ZIP che arriva qualche giorno dopo contiene tutte le playlist, i brani preferiti e la cronologia. [Importalo](import-export#import) allo stesso modo.

## Controllare le corrispondenze {#review}
::also verificare risultati, canzone sbagliata, punteggio, nessuna corrispondenza, candidati, remix invece dell’originale

In [[Downloads → Review]] vedi per ogni brano la corrispondenza migliore e un’indicazione.

| Indicazione | Significato |
|---|---|
| [[Good]] | Titolo, artista e durata coincidono. Non devi fare nulla |
| [[Check]] | Probabilmente è il brano giusto. Ascoltalo o confrontalo |
| [[Poor]] | Probabilmente è il brano sbagliato o la ricerca non ha dato risultati |
| [[Known match]] | Qualcuno su questo server ha già confermato la corrispondenza |

Il filtro [[Needs attention]] mostra solo i brani da controllare. Apri un brano per scegliere un altro risultato, cercare con parole diverse o incollare un link di YouTube. Con [[Don't import this track]] lo escludi. Remix, cover e versioni dal vivo perdono punti se il titolo su Spotify non li indica come tali.

Poi premi il pulsante con il numero di brani. Otterrai una playlist con lo stesso nome e i brani verranno scaricati uno dopo l’altro.

:::note È una copia
Le modifiche successive su Spotify non arrivano a Homejam. Per aggiornarla importa di nuovo la playlist. I brani già presenti non vengono scaricati due volte.
:::

## Playlist introvabile o illeggibile {#problems}
::also spotify_unavailable, spotify non funziona, impossibile leggere playlist, errore playlist privata

- **«Spotify non trova questa playlist oppure è privata.»** Rendila pubblica su Spotify o usa un file CSV.
- **«Impossibile leggere i dati da Spotify.»** Spotify ha cambiato qualcosa. Aggiorna il server e nel frattempo usa un file CSV. Chi gestisce il server può anche impostare [nuovi hash delle query](configuration#sources).
