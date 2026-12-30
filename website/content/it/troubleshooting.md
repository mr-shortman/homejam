---
title: Qualcosa non funziona
description: Da «non si sente niente» a «il server non parte», con ciò che aiuta.
also: problema, aiuto, guasto, non va, bug, errore
source: 8468c542379a
---
Vedi un messaggio? Scrivine le parole nella ricerca in alto oppure guarda tra i [messaggi di errore](errors).

## Il server non parte {#not-starting}
::also homejam cannot start, container si riavvia, unhealthy, crash

```sh
./setup.sh logs homejam
```

Cerca una riga con «Homejam cannot start». Dice cosa fare. I motivi più comuni sono questi.

- `PUBLIC_URL` non è un indirizzo HTTPS o `SESSION_SECRET` è troppo corto. `./setup.sh server` sistema entrambi.
- Il disco con la musica non è collegato. Collegalo e riavvia.
- La cartella dei dati non appartiene all’utente 1000: `sudo chown -R 1000:1000 data`

Se il registro cita `DATABASE_URL`, un database vuoto o due librerie, controlla [l’avvio di PostgreSQL](database#startup). Conserva i file finché non hai identificato il database da usare.

## L’indirizzo non si apre {#address}
::also pagina non si carica, connessione rifiutata, timeout, impossibile raggiungere il sito, 502 bad gateway, non raggiungibile da fuori

| Con | Controlla |
|---|---|
| Tailscale | Tailscale è attivo su questo dispositivo e sul server? MagicDNS e i certificati HTTPS sono [attivati](access#tailscale)? |
| Un dominio tuo | `getent hosts music.example.com` mostra il tuo indirizzo pubblico? Le porte 80 e 443 raggiungono il server da fuori? |
| Un proxy tuo | «502» significa che il proxy non raggiunge Homejam. Guarda [cosa deve fare](access#proxy) |

Da fuori funziona ma a casa no? Allora il router non riporta all’interno il proprio indirizzo. Spesso l’opzione si chiama «NAT loopback» o «hairpin». In alternativa inserisci il dominio con l’indirizzo locale nel DNS del router.

## Nessun certificato {#certificate}
::also errore certificato, non sicuro, errore ssl, la connessione non è privata, acme, lets encrypt non funziona

Il dominio deve portare al tuo indirizzo pubblico e le porte 80 e 443 devono essere aperte. Poi esegui questo comando.

```sh
docker compose logs caddy
```

Dopo una modifica al record DNS possono passare alcune ore prima che tutti la conoscano.

## «Expected the public HTTPS address» {#wrong-address}
::also richiesta bloccata, origine sbagliata, bad_origin, x-forwarded-proto, indirizzo sbagliato

Hai aperto un indirizzo diverso da quello della configurazione, per esempio l’indirizzo IP. Usa esattamente `PUBLIC_URL` oppure cambialo con `./setup.sh server`. Se hai un proxy tuo, forse non invia `X-Forwarded-Proto: https`.

## Non riesco ad accedere {#login}
::also password sbagliata, troppi tentativi, accesso non riuscito, disconnesso, mi disconnette sempre, cookie bloccati

- **«Troppi tentativi».** Aspetta un minuto. Dopo 20 tentativi sbagliati l’account resta chiuso ai nuovi accessi per 15 minuti.
- **Password dimenticata.** Ecco [cosa si può fare](accounts#forgot).
- **Tutti sono stati disconnessi.** È cambiato `SESSION_SECRET` o l’indirizzo, oppure sono passati 90 giorni.

## I download non riescono {#downloads}
::also non riesco a scaricare, errore youtube, tutti i download falliscono, controllo bot, http 403, errore download

1. Esegui `./setup.sh update`. Quasi sempre YouTube ha cambiato qualcosa e c’è già una versione nuova.
2. Se si parla di controllo bot o di limite di età, carica un [cookies.txt](admin#cookies).
3. Se YouTube sta limitando il server, aspetta. Riparte [da solo](downloads#pace).
4. Se il problema è un solo brano, scegli [un’altra fonte](edit-songs#source).

## Non si sente niente {#no-sound}
::also nessun suono, muto, riproduce ma non si sente, niente audio, silenzio

- Guarda il lettore. La musica suona su **un altro dispositivo**? Il pulsante con il suo nome la porta qui.
- Il volume è a zero in Homejam, nella scheda del browser o sul computer?
- Vedi [[Tap to play here]] (tocca per riprodurre qui)? Fai clic una volta.
- Su una cassa leggi [compare ma resta muta](speakers#silent) oppure [Snapcast in Docker](snapcast#docker).

## La musica si ferma {#stops}
::also musica va in pausa da sola, riproduzione si interrompe, si ferma dopo un brano, si ferma in background, ottimizzazione batteria, buffering, a scatti

- Un singolo [risultato online](search#song) viene riprodotto da solo. Per continuare l’ascolto avvia un album o un [mix](explore#play).
- **Dopo un brano.** Tre brani di fila non si potevano riprodurre oppure, in modalità offline, il resto non è sul dispositivo.
- **Su Android in background.** Alcuni telefoni fermano le app per risparmiare energia. Escludi Homejam dall’ottimizzazione della batteria nelle impostazioni di sistema.
- **Quando qualcun altro avvia la musica.** State usando [lo stesso account](devices#one-account).
- **Va a scatti fuori casa.** I brani lossless richiedono una buona connessione. [Scaricali](offline), i download sono più leggeri.

## Le modifiche non arrivano agli altri dispositivi {#live}
::also non si aggiorna, aggiornamenti in tempo reale, devo ricaricare, sincronizzazione guasta, events, non sincronizzato

Homejam ha bisogno di una connessione che resti aperta. Un proxy che mette in buffer `/api/events` la rompe. Ecco le [impostazioni per un proxy](access#proxy). Se riguarda un solo dispositivo, chiudi l’app e riaprila.

## Il disco è pieno {#disk-full}
::also spazio esaurito, memoria piena, liberare spazio, server senza spazio, eliminare vecchi file

- [[Settings → Admin → Storage]] mostra cosa occupa quanto spazio.
- [Sposta la musica](move#two-disks) su un disco più grande.
- Se hai già delle copie in altre sedi, [sposta sui nodi i brani che ascolti di rado](nodes#space).
- Rimuovi le vecchie immagini Docker: `docker image prune`
- Dopo `./setup.sh move` o un ripristino, nella cartella precedente possono esserci ancora vecchie copie.

## È lento {#slow}
::also lentezza, server lento, raspberry pi lento, cpu alta, ricerca lenta

- **I download** sono lenti [di proposito](downloads#pace).
- La prima [conversione in AAC](folders#aac) di un brano lossless può richiedere qualche secondo, anche per i file caricati e i CD.
- **La prima ricerca per suono** carica un modello grande. Su un computer piccolo [disattivala](configuration#search).
- **Dopo aver aggiunto una cartella di musica** grande il server lavora per ore. Nel frattempo la musica continua.

## Ancora in difficoltà? {#ask}
::also segnalare un bug, issue github, contatto, chiedere aiuto, assistenza

Apri una [issue su GitHub](https://github.com/mr-shortman/homejam/issues) e scrivi cosa hai fatto, cosa ti aspettavi e le righe di `./setup.sh logs`. Rileggile prima di pubblicarle e togli indirizzi e nomi che devono restare privati.
