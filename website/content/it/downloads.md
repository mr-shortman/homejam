---
title: Seguire i download
description: Cosa si sta scaricando, cosa richiede il tuo intervento e come rimediare agli errori.
also: importazioni, pagina download, avanzamento, coda download, freccia con numero
source: ebd78144872c
---
La freccia in alto nell’app web apre [[Downloads]]. Il numero accanto indica quanti brani si stanno scaricando. Un puntino segnala che serve il tuo intervento.

## La pagina {#page}
::also da controllare, in corso, completati, archivio

| Sezione | Cosa trovi |
|---|---|
| [[Needs you]] | Corrispondenze di Spotify da controllare, file caricati in attesa, importazioni con brani non riusciti |
| [[Loading]] | Operazioni in corso e stato di avanzamento |
| [[Done]] | Operazioni concluse. Dopo un giorno passano da sole nell’archivio |
| [[Archive]] | Tutte le operazioni precedenti. [[Clear archive]] svuota l’elenco, senza mai eliminare i brani scaricati |

## Fermare, riprovare, eliminare {#actions}
::also annullare download, interrompere importazione, riprovare, eliminare importazione, ripetere download falliti

- **[[Stop]]** conserva i brani già scaricati. Gli altri scompaiono dalla libreria.
- **[[Try again]]** riprova solo i download non riusciti.
- **[[Delete]]** rimuove la voce e i brani mai scaricati. Quelli già scaricati restano.

## Perché i download sono lenti? {#pace}
::also download lenti, pausa tra download, velocizzare, limite richieste, 7 secondi, fermo, bloccato

Per evitare blocchi da parte di YouTube, Homejam lascia passare circa 7 secondi tra l’avvio di due download sulla stessa connessione. Dopo un periodo di inattività i primi tre possono partire senza attesa. I brani che vuoi ascoltare hanno la precedenza sulle importazioni in blocco.

Se YouTube blocca una connessione, i [nodi in altre sedi](nodes#loading) possono continuare. Se tutte le connessioni disponibili sono bloccate, Homejam riprova dopo 15 minuti, poi dopo 30 e infine dopo un’ora. SoundCloud e i tuoi file continuano a funzionare.

Chi gestisce il server può modificare la pausa con [`DOWNLOAD_PAUSE_S`](configuration#downloads). Una pausa più breve aumenta il rischio di blocchi.

## Un brano non si scarica {#failed}
::also download fallito, non disponibile, limiti di età, blocco geografico, controllo bot

Trovi il motivo nella voce corrispondente. In [Messaggi di errore](errors#downloads) trovi tutte le cause e le soluzioni. Nella maggior parte dei casi basta [aggiornare il server](updates) o caricare un file [cookies.txt](admin#cookies).
