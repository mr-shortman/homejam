---
title: Cosa ti serve
description: Come scegliere il computer e l’indirizzo. Pianifica l’installazione e ottieni i comandi da eseguire.
also: requisiti, hardware, prima di installare, pianificazione, quale computer
source: 972dfd655146
---
## Il computer {#hardware}
::also requisiti, raspberry pi, nas, mini pc, hardware, quanta ram, quanta memoria mi serve, quanto spazio su disco, mac, server windows

Ti serve un computer con **Linux** sempre acceso, per esempio un mini PC, un vecchio portatile o un Raspberry Pi 4 o successivo. A installare il resto, Docker compreso, pensa `setup.sh`.

| | Requisiti minimi |
|---|---|
| Processore | 64 bit, PC o ARM |
| Memoria | 2 GB. Con la [ricerca per suono](sound-search) 4 GB |
| Disco | 2 GB per il programma più lo spazio per la musica |

Con 4 MB per brano, in 100 GB entrano circa 25.000 brani. Serve spazio aggiuntivo per copertine, database e [copie per l’ascolto](folders#aac) e spesso decine di MB per ogni brano lossless. Riserva spazio per i [backup](backup#contents) su un altro disco o su un [nodo](nodes).

:::note Hai solo un Mac o un PC Windows?
Per dare un’occhiata scegli **Only try it out** (solo una prova). Funziona anche su Mac con Docker Desktop. Per l’uso quotidiano scegli Linux. Per le [casse](speakers) serve comunque Linux.
:::

## L’indirizzo {#address}
::also come accedere, tailscale o dominio, accesso da fuori casa, come raggiungere il server

È la scelta più importante. I telefoni richiedono HTTPS e tutte queste soluzioni lo offrono. Puoi sempre cambiare idea con `./setup.sh server`.

| Soluzione | Quando conviene | Cosa ti serve |
|---|---|---|
| [Tailscale](access#tailscale) | Per i tuoi dispositivi e qualche amico. Non esponi nulla a internet | Un account Tailscale gratuito e l’app su ogni dispositivo |
| [Dominio tuo](access#domain) | Per chiunque abbia un link, anche gli ospiti di una festa | Un dominio che punti al server e le porte 80 e 443 aperte sul router |
| [Proxy tuo](access#traefik) | Se usi già Traefik, Caddy o nginx | Con Traefik in Docker non serve altro, lo script lo trova da solo |

## Pianifica l’installazione {#planner}
::also configuratore, generatore di comandi, quali opzioni, procedura guidata

Seleziona quello che vuoi. Sotto vedrai cosa ti serve e cosa digitare.

::planner
