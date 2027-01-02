---
title: Configurare un nodo
description: Conserva un backup cifrato altrove, distribuisci i download o trasmetti musica da un’altra connessione.
also: nodi e backup, secondo computer, fuori casa, homejam-node, disco aggiuntivo
source: 014ef2765b36
---
Un nodo è un programma su un altro computer. Si collega al tuo server, che continua a gestire account, permessi e playlist. Per i backup scegli un computer in un altro edificio che possa restare acceso. Servono spazio su disco e accesso al server. Occorre aprire porte in ingresso solo per lo [streaming diretto](#delivery).

## Collegare il computer {#setup}
::also installare un nodo, aggiungere nodo, token del nodo, setup.sh node, docker compose, configurare un nodo, collegare un nodo

Esegui questi comandi sul computer che ospiterà il nodo.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh node
```

1. Inserisci l’indirizzo del server e accedi come amministratore. Se il computer è di un’altra persona, usa il token come spiegato sotto.
2. Dai un nome al nodo. Per **Place** (luogo) usa lo stesso nome per tutti i nodi nella stessa sede. Lascia il campo vuoto se il nodo è dove si trova il server.
3. Scegli una cartella dedicata con un percorso assoluto, per esempio `/mnt/disk/homejam-backup`. Se serve, limita lo spazio. Decidi se il nodo può scaricare musica e conservare copie riproducibili.
4. Apri [[Settings → Admin → Nodes and backups]]. Controlla che il nodo sia online e [salva la chiave del backup](backup#nodes). Ora può iniziare il primo backup.

![Finestra per aggiungere un nodo e scegliere se può scaricare, conservare e trasmettere brani](nodes)

:::details Collegare un nodo senza condividere la password di amministratore
Scegli [[Add node]] nell’area di amministrazione. Inserisci il luogo in [[Place]] e scegli quali operazioni consentire. Invia in privato a chi gestisce il nodo il token `bd_` da usare con `setup.sh node` oppure il file Compose generato.

Salva il file come `compose.node.yaml`, indica in `source` una cartella esistente di proprietà dell’utente 1000 e controlla le opzioni. Il file generato abilita i download e le copie riproducibili. Per i soli backup imposta sia `LOAD_MUSIC` sia `KEEP_MUSIC` su `"false"`.

```sh
docker compose -f compose.node.yaml up -d
```
:::

Per limitare la banda usata dai backup, scegli [[Change]] (modifica) nel menu del nodo e imposta [[Highest upload speed (Mbit/s)]] (velocità massima in uscita). Lascia il campo vuoto per rimuovere il limite.

## Distribuire i download {#loading}
::also scaricare musica, importazioni più veloci, youtube bloccato, connessione internet, luogo, load_music

Con [[Loads music for the server]] e `LOAD_MUSIC=true` il nodo può scaricare brani e aiutare nelle ricerche. I nodi nello stesso luogo condividono un limite di download. Se una connessione è bloccata, le altre continuano a funzionare. Un brano che solo il server riesce a scaricare potrebbe dover aspettare.

Il nodo vede cosa cerca, senza il nome del tuo account né i cookie del server. Aggiornalo con `./setup.sh update` sul computer del nodo. Se hai usato solo il file generato, scarica l’immagine con `docker compose -f compose.node.yaml pull` e ripeti il comando di avvio.

## Conservare copie riproducibili {#copies}
::also conservare musica, file in chiaro, file caricati, existing_music, seconda libreria

Con [[Keeps songs that can be played]] e `KEEP_MUSIC=all` il nodo salva normali file audio in `music/` accanto al backup cifrato. **Chiunque abbia accesso ai file può ascoltarli.** I brani privati sono esclusi: quando rendi privato un brano, il server, se serve, lo riprende dal nodo e poi elimina le copie. Con `own` conservi solo i file forniti dagli utenti.

Il server può recuperare da un nodo i file audio mancanti. Disattivando [[Songs also in the encrypted backup]] puoi risparmiare spazio, ma per ripristinare quei brani serviranno le copie riproducibili. I file caricati che un nodo ha solo in un altro formato, per esempio gli MP3, restano sempre nel backup.

## La prima copia su un disco {#disk}
::also riempire un nodo, disco esterno, disco usb, la prima copia dura giorni, upload lento, disk-for-node, fill-node

Una raccolta grande impiega giorni via Internet. Con un disco esterno si fa prima:

1. **Sul server:** monta il disco ed esegui `./setup.sh disk-for-node /mnt/disk`. Scegli il nodo: i brani che ha già vengono saltati.
2. **Sul nodo:** collega il disco ed esegui `./setup.sh fill-node /mnt/disk`. Ogni brano viene controllato. Poi il server invia solo quello che manca.

Puoi interrompere entrambi e ripetere lo stesso comando: riprende da dove era arrivato. Se il disco è troppo piccolo, portalo al nodo e torna a prendere il resto. L’utente 1000 deve poter scrivere sul disco: monta exFAT e NTFS con `uid=1000`.

I brani danneggiati sul disco vengono saltati e il server li invia via Internet. Se invece vuoi riscriverli, esegui di nuovo `disk-for-node` e fagli confrontare i brani.

Se nel frattempo il server non deve inviare nulla, disattiva [[Keeps songs that can be played]] finché il disco non è arrivato.

:::details Senza setup.sh
Nella cartella del server, poi in quella del nodo:

```sh
docker compose run --rm --no-deps --entrypoint python -v /mnt/disk:/disk homejam -m homejam.node_disk write /disk
docker compose -f compose.node.yaml run --rm --no-deps -v /mnt/disk:/disk:ro node python -m homejam_node fill /disk
docker compose -f compose.node.yaml restart node
```
:::

## Liberare spazio sul server {#space}
::also spostare brani ascoltati di rado, limite spazio, rimuovere nodo, svuotare nodo

:::warning Salva gli originali prima di spostare i brani
Lo spostamento può eliminare dal server anche i file originali caricati. Le copie sui nodi suonano allo stesso modo, ma non hanno i tag originali. Dei file caricati in formati con perdita diversi da AAC, come MP3, l’originale resta sul server.
:::

In [[Line and space of the server]] attiva [[Move rarely played songs to nodes]] e scegli quanti GB tenere. All’inizio l’opzione è disattivata. Il server elimina prima i file locali dei brani che nessuno ascolta da più tempo. Per i file caricati servono copie in altri due luoghi, per gli altri brani basta un altro luogo. Le [cartelle musicali](folders) restano intatte. Quando ascolti il brano, torna sul server. I file usati nell’ultima ora restano sul server, che quindi può superare temporaneamente il limite.

Se il nodo che vuoi rimuovere ha l’unica copia di un brano, scegli [[Empty it first]]. Aspetta che i brani tornino sul server e poi rimuovi il nodo. Se cambi idea, premi [[Keep this node]]. I backup rimangono sul nodo.

## Trasmettere direttamente a chi ascolta {#delivery}
::also streaming diretto, upload lento, ipv4 pubblico, dominio, caddy, porta nodo, linea occupata

1. Scegli un nodo in un altro luogo con brani riproducibili. Fai puntare un dominio al suo indirizzo IPv4 pubblico. Il solo IPv6 non basta.
2. Esegui `./setup.sh node` e indica l’indirizzo HTTPS del nodo. Inoltra le porte 80 e 443 al nodo per Caddy oppure usa un tuo proxy verso `127.0.0.1:8090`.
3. Attiva [[Sends songs directly to listeners]]. Il server verifica l’indirizzo. Se non funziona, la riproduzione passa al server.

L’app riceve un link temporaneo per ogni brano. Il nodo vede l’indirizzo IP di chi ascolta e il brano. Casse, feste nel browser e download dell’app per iPhone continuano a usare il server. Imposta [[Upload of the server (Mbit/s)]] per dare priorità all’ascolto rispetto a backup e download. Quando la banda scarseggia, i nuovi flussi possono passare ad AAC.

## Scegliere la sorgente di riproduzione {#source}
::also sorgente preferita, scegliere un nodo, cambiare sorgente, server principale, automatico, per dispositivo

Quando un nodo offre lo streaming diretto, apri [[Settings → Playback → Songs come first from]] (sorgente preferita) nel browser o nell’app per desktop, Android o iPhone. La scelta vale solo per questo dispositivo a partire dal brano successivo.

| Scelta | Prima sorgente usata dall’app |
|---|---|
| [[Automatic]] | Il server principale se sei nella sua rete, altrimenti il nodo con più banda disponibile |
| [[Main server]] | Il server principale finché la sua connessione ha banda libera. Fuori casa può subentrare un nodo |
| Un nodo scelto per nome | Quel nodo anche a casa. Fuori casa l’app può provare altri nodi prima di ricorrere al server |

Se la sorgente è irraggiungibile, è occupata o non ha il brano, Homejam ne prova un’altra. I brani privati arrivano sempre dal server principale. Chi ascolta vede i nomi dei nodi, ma le loro posizioni restano nascoste.

## Impostazioni del nodo {#variables}
::also configurare nodo, compose.node.yaml, node_folder, backup_max_gb, music_max_gb, node_public_url

Questi valori predefiniti valgono per i file Compose inclusi. Dopo aver modificato `.env` esegui `docker compose up -d`.

| Variabile | Significato |
|---|---|
| `SERVER_URL`, `NODE_TOKEN` | Indirizzo del server e token del nodo |
| `NODE_SERVER_URL` | Impostato da `setup.sh` quando il nodo gira sullo stesso computer di un server accessibile solo in locale |
| `NODE_FOLDER` | Cartella sul computer, montata come `BACKUP_FOLDER=/backup` |
| `BACKUP_MAX_GB`, `MUSIC_MAX_GB` | Limiti separati per backup e brani riproducibili. Lascia vuoto per usare lo spazio disponibile |
| `KEEP_DELETED_DAYS` | I file eliminati dai backup restano per 30 giorni di attività del nodo |
| `LOAD_MUSIC` | `true` per impostazione predefinita. Consente ricerche e download |
| `KEEP_MUSIC` | `false` nel file incluso, `all` in quello generato dal pannello di amministrazione. Con `own` solo file forniti dagli utenti |
| `NODE_PUBLIC_URL` | Indirizzo HTTPS pubblico per lo streaming diretto |
| `NODE_PORT` | Porta locale per il tuo proxy (`NODE_PROXY=own`), predefinita `8090` |
| `EXISTING_MUSIC` | Cartella dati di un altro server Homejam, montata in sola lettura come `LIBRARY_FOLDER`. Fornisce i brani conosciuti tramite ID |

Per gli avvisi e il recupero dei dati vedi [Backup e ripristino](backup#restore-node).
