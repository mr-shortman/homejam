---
title: Messaggi di errore
description: Tutti i messaggi dell’app che richiedono una spiegazione, con ciò che aiuta.
also: errore, messaggio, codice, cosa significa
source: 4ae5a4093ee5
---
I titoli sono i messaggi esattamente come li mostra l’app, in inglese. Subito sotto trovi il significato.

## Download {#downloads}
::also errori di download, errori di importazione

::error bot_detected | YouTube ha bloccato il download (controllo bot).
YouTube scambia il server per un robot. Un amministratore deve caricare un [cookies.txt](admin#cookies). I download in attesa ripartono poi da soli.
::error youtube_rate_limited | YouTube sta limitando i download del server.
Questa connessione è in pausa. Se non ce ne sono altre disponibili, Homejam riprova dopo 15 minuti. [Limiti dei download](downloads#pace)
::error age_restricted | Il video ha un limite di età.
YouTube vuole vedere un account di un adulto. Aiuta un [cookies.txt](admin#cookies), oppure scegli [un’altra fonte](edit-songs#source) per il brano.
::error video_private | Il video è privato.
Chi l’ha caricato lo ha nascosto. Cercane un altro.
::error video_unavailable | Il video non è disponibile o è stato rimosso.
Non c’è più, o non c’è mai stato. Cercane un altro e assegnalo al brano in [[Edit → Source]].
::error geo_blocked | Il video non è disponibile nel paese del server.
Non può essere mostrato nel paese in cui si trova il server. Cerca un’altra versione.
::error members_only | Il video è solo per gli abbonati del canale.
Lo vedono solo i membri paganti del canale.
::error drm_protected | Il brano è protetto da copia e non si può scaricare.
Di solito sono brani ufficiali su SoundCloud. Cerca piuttosto su YouTube Music.
::error live_stream | Le dirette non sono supportate.
Aspetta che la diretta finisca e sia disponibile come video normale.
::error network_error | Problema di rete durante il download.
Homejam riprova da solo, tre volte. Se il problema resta, controlla la connessione a internet del server.
::error processing_failed | Non è stato possibile elaborare l’audio.
L’audio è arrivato, ma è danneggiato o insolito. Riprova, poi scegli un’altra fonte.
::error unsupported_url | Questo tipo di link non è supportato.
Set e profili di SoundCloud e album di Spotify non funzionano. [Cosa funziona](search#links)

## Ricerca e fonti {#sources}
::also errori di ricerca, errori spotify, errori youtube music

::error ytmusic_rate_limited | YouTube Music sta limitando le richieste.
Aspetta qualche minuto o passa a YouTube nella ricerca.
::error ytmusic_unavailable | YouTube Music non è raggiungibile.
Di solito passa presto. Se resta, [aggiorna il server](updates).
::error ytmusic_not_found | Il contenuto non è più disponibile su YouTube Music.
Ripeti la ricerca o scegli [un’altra fonte](search#sources).
::error spotify_playlist_not_found | Spotify non conosce questa playlist, oppure è privata.
Rendi pubblica la playlist in Spotify oppure usa un [file CSV](spotify#csv).
::error spotify_unavailable | Non è stato possibile leggere Spotify.
Spotify ha cambiato qualcosa. [Aggiorna il server](updates) e nel frattempo usa un [file CSV](spotify#csv).
::error invalid_csv | Il file CSV non ha colonne per titolo e artista.
La prima riga del file deve indicare le colonne per titolo e artista. Nei file di Exportify è così.
::error soundcloud_unavailable | SoundCloud non è raggiungibile.
Di solito passa presto. Se resta, [aggiorna il server](updates).
::error sound_search_failed | La ricerca per suono al momento non funziona.
Spesso il server ha troppo poca memoria. [Altri dettagli](analyzer#server-memory)

## File {#files}
::also errori di caricamento, errori dei file

::error storage_full | Sul server non c’è più spazio.
Chi gestisce il server deve [liberare spazio](troubleshooting#disk-full).
::error too_large | Il file è troppo grande.
I file audio possono arrivare a 1 GB, le copertine a 5 MB.
::error invalid_audio | Non è un file audio leggibile.
Il file è danneggiato, protetto da copia o non contiene audio.
::error upload_incomplete | Il file non è arrivato per intero.
La connessione si è interrotta. Riprova. Se succede con tutti i file grandi, forse un [proxy](access#proxy) limita la dimensione.
::error already_in_library | Questo file è già nella libreria.
Non devi fare nulla.
::error cd_read_failed | Non è stato possibile leggere il CD.
Pulisci il disco dal centro verso l’esterno e [riprova con il brano](own-files#cd).

## Dispositivi e casse {#devices}
::also errori dei dispositivi, errori delle casse

::error device_asleep | Apri prima Homejam su questo dispositivo.
I telefoni si addormentano quando nessuno li guarda e niente può svegliarli. [Altri dettagli](devices#sleep)
::error device_offline | Il dispositivo non è raggiungibile.
È spento, non ha internet oppure lì Homejam è chiuso.
::error transfer_not_found | L’altro dispositivo ha risposto troppo tardi.
Apri Homejam sull’altro dispositivo e riprova.
::error speaker_in_use | Qualcun altro sta ascoltando su questa cassa.
L’app ti chiede se vuoi [prenderne il controllo](speakers#take).
::error speakers_not_groupable | Queste casse non possono suonare insieme.
Si possono selezionare insieme solo le casse di [Snapcast](snapcast#rooms).
::error volume_not_supported | Il volume di questo dispositivo non si può regolare.
Un iPhone ascolta solo i propri tasti.
::error player_conflict | Nel frattempo la riproduzione è cambiata.
Qualcuno o un altro dispositivo è stato più veloce. Rifallo.
::error too_many_borrowed | La coda contiene troppi brani in prestito.
[Conserva](radio#keep) i tuoi preferiti e svuota la coda prima di aggiungere altri brani.
::error invalid_bridge_token | Il token del bridge non è valido.
Il bridge è stato eliminato nell’app oppure `SESSION_SECRET` è cambiato. Esegui di nuovo `./setup.sh bridge`.
::error unknown_model | L’analizzatore e il server non hanno la stessa versione.
[Aggiorna](updates) il server e l’analizzatore.

## Nodi e backup {#nodes}
::also errore nodo, restic, chiave di backup persa, linea occupata

::error node_not_found | Nodo non trovato.
Controlla l’elenco dei [nodi](nodes#setup). Un nodo rimosso ha bisogno di un nuovo token.
::error restic_missing | Sul server manca restic.
[Aggiorna](updates) l’immagine del server. Se non usi Docker, installa restic sul server.
::error backup_key_not_saved | Prima salva la chiave di backup altrove.
Conserva la [chiave di backup](backup#nodes) fuori dal server e conferma di averlo fatto.
::error backup_key_missing | Il server ha perso la chiave di backup.
Inserisci la chiave salvata in [[Nodes and backups]]. Solo quella chiave può aprire i backup esistenti.
::error wrong_backup_key | La chiave non corrisponde.
Usa la chiave di backup del server originale. Il token che inizia con `bd_` serve solo a collegare il nodo.
::error line_busy | La banda disponibile non basta per un brano lossless.
Riprova più tardi. Un amministratore può controllare il [limite di banda](nodes#delivery).
::error node_has_only_copies | Alcuni brani esistono solo su questo nodo.
[Svuota il nodo](nodes#space) prima di rimuoverlo. Lascialo online finché i brani non sono tornati.

## Trasferimento di librerie {#transfer}
::also errore trasferimento, unione fallita, proxy

::error invalid_transfer_token | Il codice è scaduto o il trasferimento è stato annullato.
Chiedi un [nuovo codice](merge-servers#steps) al server che riceve.
::error transfer_unreachable | L’altro server non è raggiungibile.
Verifica che il mittente raggiunga l’indirizzo pubblico del destinatario.
::error transfer_too_new | Il server che invia è più recente.
[Aggiorna](updates) prima il server che riceve.
::error transfer_invalid | La libreria ricevuta non è valida.
Controlla il registro e il database del mittente. Avvia un nuovo trasferimento con una nuova istantanea.
::error transfer_proxy | Il proxy del destinatario rifiuta il trasferimento.
Controlla il limite di caricamento e le regole di accesso del proxy, poi [riprova](merge-servers#retry).
::error transfer_receiver_full | Il disco del destinatario è pieno.
[Libera spazio](troubleshooting#disk-full) sul server che riceve. Il mittente riprenderà da solo.
::error transfer_sender_storage | Il mittente non riesce a leggere la libreria.
Controlla che il disco della musica del mittente sia montato e leggibile. I tentativi continuano.
::error storage_failed | Il destinatario non riesce a scrivere nella cartella dei dati.
Controlla disco, permessi di scrittura e registro del destinatario. Il mittente continua a riprovare.

## Account {#account}
::also errori di accesso, errori degli inviti

::error rate_limited | Troppi tentativi. Aspetta un minuto.
Cinque tentativi al minuto. Aspetta un momento.
::error invite_invalid | Il link di invito non è valido, è già stato usato o è scaduto.
Un link vale 7 giorni e per un solo account. Chiedine uno [nuovo](accounts#invite).
::error bad_origin | Richiesta bloccata (origine sbagliata).
Hai aperto Homejam a un indirizzo diverso da quello con cui è stato configurato. [Altri dettagli](troubleshooting#wrong-address)
::error wrong_setup_code | Il codice di configurazione è sbagliato.
`./setup.sh link` mostra il link giusto.
::error offline | Nessuna connessione al server.
C’è internet? Tailscale è attivo? Il server è acceso? [Altri dettagli](troubleshooting#address)
::error offline_mode | Non è possibile in modalità offline.
L’hai attivata tu in [[Settings → Offline → Offline mode]].
::error track_used_by_others | Altri hanno già questo brano tra i preferiti o nelle playlist, quindi non può più diventare privato.
Non puoi toglierlo agli altri. Puoi però [eliminare](library#delete) un brano che hai importato tu.

## Feste e radio {#party}
::also errori delle feste, errori della radio

::error guest_limit | Hai 5 brani in attesa.
Ogni ospite può avere 5 brani in attesa. Togli una richiesta o aspetta che parta un brano.
::error party_full | Ci sono troppi ospiti alla festa.
La festa ha già 100 ospiti. Aspetta che esca qualcuno.
::error party_queue_full | La coda della festa è piena.
Possono esserci fino a 1000 brani in attesa. Rimuovine alcuni o lasciali suonare.
::error party_library_only | Sono ammessi solo brani della libreria.
Scegli un brano condiviso. Chi organizza può consentire le [richieste online](party#guests).
::error no_party_speaker | Attiva prima una cassa.
Scegli almeno un dispositivo in [[Speakers]] (casse) nella festa.
::error device_not_supported | Questo dispositivo non può suonare in una festa.
La sua app o il bridge sono troppo vecchi. Aggiornali.
::error radio_in_party | In una festa non c’è la radio.
Esci dalla festa per avviarne una.
::error radio_private_file | Per i file privati non c’è la radio, perché i loro titoli non vengono inviati a YouTube.
Condividi il brano o parti da un altro.
::error radio_no_moods | Il brano non è ancora stato analizzato, quindi non si può confrontare la sua atmosfera.
Per le atmosfere serve un [analizzatore](analyzer).
