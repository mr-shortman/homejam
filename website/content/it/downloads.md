---
title: Seguire i download
description: Cosa si sta scaricando, cosa richiede il tuo intervento e come rimediare agli errori.
also: importazioni, pagina download, avanzamento, coda download, freccia con numero
source: fd1bd592309c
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

È voluto. Tra un download e l’altro passano circa 7 secondi perché YouTube blocca i server che fanno richieste troppo frequenti. Per cento brani ci vogliono circa 12 minuti. Dopo un periodo di inattività i primi tre partono subito. I singoli brani hanno la precedenza su album e playlist.

Se YouTube limita comunque il server, tutti i download da YouTube si fermano per 15 minuti, poi per 30, poi per un’ora. Ripartono da soli. Premere i pulsanti non serve. Nel frattempo SoundCloud e i tuoi file vanno avanti.

Chi gestisce il server può modificare la pausa con [`DOWNLOAD_PAUSE_S`](configuration#downloads). Una pausa più breve aumenta il rischio di blocchi.

## Un brano non si scarica {#failed}
::also download fallito, non disponibile, limiti di età, blocco geografico, controllo bot

Trovi il motivo nella voce corrispondente. In [Messaggi di errore](errors#downloads) trovi tutte le cause e le soluzioni. Nella maggior parte dei casi basta [aggiornare il server](updates) o caricare un file [cookies.txt](admin#cookies).
