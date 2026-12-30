---
title: Le parole di questa guida
description: Brevi spiegazioni per tutto ciò che è tecnico.
also: glossario, termini, significato, definizione, dizionario
source: c818d4f793bf
---
Per ascoltare musica non serve conoscere queste parole. Compaiono solo dove si configura o si gestisce un server.

## Homejam {#homejam-terms}
::also significato di bridge, significato di analizzatore, cos’è un bridge

| Parola | Significato |
|---|---|
| **Server** | Il programma con la tua libreria musicale, e anche il computer su cui gira |
| **Amministratore** | Un account che può invitare e rimuovere altri utenti e vede le impostazioni del server. Il primo account lo è |
| **Bridge** | Un piccolo programma a casa tua che riproduce la musica sulle [casse](speakers) |
| **Analizzatore** | Un programma che ascolta ogni brano una volta, per la [ricerca per suono](analyzer) |
| **Nodo** | Un [programma facoltativo su un altro computer](nodes) per backup, download e streaming |
| **Importazione** | Portare musica nella libreria, da qualsiasi parte arrivi |
| **Download** | Due cose: ciò che il server scarica da YouTube e ciò che il telefono conserva per l’ascolto [offline](offline) |
| **Originale** | Il file così come lo hai caricato. Homejam può [riprodurre direttamente alcuni formati](quality#names) |

## Server e rete {#network-terms}
::also cos’è docker, cos’è https, cos’è un dominio, cos’è un reverse proxy, cos’è tailscale

| Parola | Significato |
|---|---|
| **Docker** | Fa girare i programmi in scatole chiuse (container), così non hanno bisogno di altro dal tuo computer. Lo installa `setup.sh` |
| **Compose** | La parte di Docker che avvia più container a partire da un file |
| **`.env`** | Il file con le impostazioni del server, accanto a `setup.sh` |
| **HTTPS** | La connessione cifrata. I telefoni la pretendono prima che una pagina web possa comportarsi come un’app |
| **Dominio** | Un indirizzo come `music.example.com` che prendi in affitto |
| **Record DNS** | La voce che dice a quale computer porta un dominio |
| **Reverse proxy** | Un programma che riceve le richieste da internet, le cifra e le inoltra, per esempio Caddy, Traefik o nginx |
| **Tailscale** | Collega i tuoi dispositivi in una rete privata, ovunque siano. Niente è aperto verso internet |
| **Porta** | Un ingresso numerato di un computer. Le pagine web usano 80 e 443 |

## Audio {#audio-terms}
::also cos’è flac, cos’è aac, cosa vuol dire lossless

| Parola | Significato |
|---|---|
| **Lossless, FLAC** | Compresso senza togliere nulla, al massimo circa 60 MB per brano |
| **AAC** | Compresso in modo che quasi non si senta cosa manca, circa 4 MB per brano. Lo riproduce qualsiasi dispositivo |
| **Dissolvenza incrociata** | La fine di un brano e l’inizio del successivo suonano insieme |
