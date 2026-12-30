---
title: Cos’è Homejam?
description: Un servizio musicale come Spotify, che gira a casa tua e appartiene a te.
also: informazioni, introduzione, alternativa a spotify, come funziona, funzioni
source: eb6d9521b539
---
Homejam è un servizio musicale che gestisci tu. Un computer di casa conserva i brani e puoi ascoltarli dal telefono, dal browser o dalle casse. Ogni persona della tua famiglia o della tua cerchia di amici ha un account.

[Inizia dal primo brano](quickstart) o [pianifica l’installazione](plan#planner).

![La pagina iniziale di Homejam con gli ultimi brani che hai ascoltato](home)

## Cosa puoi fare {#features}
::also funzionalità, funzioni, possibilità

| | |
|---|---|
| **Aggiungere musica da più fonti** | [Cerca su YouTube Music](search) brani, album e artisti, importa [playlist di Spotify](spotify), carica [i tuoi file](own-files), leggi CD audio o ascolta [una raccolta che hai già](folders) |
| **Ascoltare ovunque** | Dal browser, su Linux, Windows, Android e iPhone, anche [offline](offline) e senza perdita di qualità se lo consente la fonte |
| **Controllare tutto da qualsiasi dispositivo** | Ogni dispositivo [controlla tutti gli altri](devices). Con un programmino in più puoi controllare anche [Chromecast, Sonos, DLNA e Snapcast](speakers) |
| **Fare festa insieme** | A una [festa](party) tutti condividono la stessa coda. Agli ospiti basta un link per aggiungere brani, anche senza account |
| **Scoprire musica** | In [Esplora](explore) trovi consigli quotidiani, mix e novità. Puoi anche avviare una [radio](radio) o [cercare per atmosfera](sound-search) |
| **Tenere qualcosa per te** | Solo tu vedi i [brani privati](private). Non li vede nemmeno l’amministratore |

## I componenti e come funzionano insieme {#parts}
::also architettura, componenti, struttura, server bridge analizzatore

::diagram

- **Il server** scarica, conserva e trasmette la musica. L’installazione include il [database PostgreSQL](database) per account, playlist e dettagli dei brani.
- **Le app** si collegano al tuo server. Possono anche riprodurre i brani direttamente da un nodo.
- **Il bridge** è facoltativo. Gira a casa tua e permette al server di riprodurre musica sulle [casse](speakers).
- **L’analizzatore** è facoltativo. Gira su un computer più potente e ascolta ogni brano una volta per consentire la [ricerca per suono](analyzer).
- **Un [nodo](nodes)** su un altro computer può conservare [backup](backup#nodes) cifrati, aiutare con i download e trasmettere brani.

## Cosa manca {#not}
::also testi canzoni, video, podcast, statistiche, subsonic, funzioni mancanti, limiti, app macos, alexa

- Niente **video**, **testi delle canzoni** o statistiche annuali.
- Non c’è un’app desktop per macOS. Puoi usare [l’app web](apps#browser).
- Non c’è un’interfaccia per le app Subsonic. Homejam ha le proprie app.
- Il [bridge](speakers#compare) non supporta AirPlay né Alexa.

## Quanto costa {#cost}
::also prezzo, gratis, abbonamento, open source, licenza

Niente. Homejam è open source con licenza MIT, senza pubblicità, abbonamenti o servizi cloud dietro le quinte. Ti serve un computer sempre acceso, che consuma un po’ di corrente.

Un componente ha una licenza a parte. Il modello MuQ-MuLan per la ricerca per suono si può usare solo per scopi non commerciali.

## È consentito? {#legal}
::also è legale, illegale, diritto d’autore, copyright, termini di servizio, youtube

:::warning Solo per uso privato
Scaricare da YouTube viola i termini di servizio di YouTube e può avere conseguenze in materia di diritto d’autore. Usa Homejam solo per te e per una cerchia ristretta. Dai un account solo a persone che conosci.
:::

Ecco perché si entra solo su invito e solo chi ha effettuato l’accesso riceve l’audio. Per i tuoi file, CD e cartelle di musica, Homejam non contatta mai YouTube.
