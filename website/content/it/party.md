---
title: Feste
description: Tutti condividono la stessa coda e ogni dispositivo può fare da cassa.
also: ascoltare insieme, sessione di gruppo, jam, ospiti, amici, multiroom, coda condivisa
source: 70c1d51c8606
---
Avvia una festa dall’elenco dei dispositivi. Tocca il pulsante dei dispositivi sul lettore, poi [[Start a party]] (avvia una festa). La festa parte con la tua coda. Quando finisce, ritrovi la tua coda com’era prima.

![Una festa con la coda e i partecipanti](party)

## Chi può partecipare? {#who}
::also invitare amici, interna, festa pubblica, organizzatore

- **[[Only invited people]]** (solo su invito). Scegli gli utenti del server in [[Invite people]]. Vedranno l’invito nell’app.
- **[[Also guests with the link]]** (anche ospiti con il link). Entra chiunque abbia il link o il codice QR, anche senza account. Puoi cambiare questa impostazione in seguito.

Chi ha un account può invitare altri utenti, aggiungere e saltare brani e riordinare la coda. Solo chi organizza la festa può rimuovere persone, aprire la festa agli ospiti e concluderla. Se esce, il ruolo passa a chi partecipa da più tempo.

## Aggiungere un brano dal web {#online}
::also cercare online alla festa, youtube, soundcloud, riproduci subito, caricamento, brano saltato, coda festa

Tocca un [risultato della ricerca](search#song) o un brano in [Explore](explore). Anche da un album aggiungi solo quel brano. Lo vedi subito nella coda. Mentre si carica, può passare avanti il primo brano già pronto. Se il download fallisce, il brano sparisce e chi lo ha aggiunto ne vede il motivo. La coda della festa può contenere fino a 1000 brani in attesa.

Per cambiare musica subito, usa il pulsante di riproduzione accanto al risultato online o [[Play now for everybody]] nel menu del brano. La musica prosegue fino a quando il nuovo brano è pronto. Se nel frattempo qualcuno passa al brano successivo, la richiesta si annulla.

I brani nuovi sono in prestito per circa **48 ore** e restano disponibili finché sono in coda. Con un «Mi piace», con [[Keep]] o aggiungendo un brano a una playlist lo salvi nella libreria **condivisa**, anche se di solito importi in privato. Per averne una copia tua, importalo separatamente in privato.

## Ospiti senza account {#guests}
::also codice qr, link festa, pagina ospiti, cinque brani, limitare ospiti, solo libreria

Apri [[Show link and QR code]]. Possono partecipare fino a **100 ospiti**. Ciascuno vede cosa sta suonando, può avere **5 brani in attesa** e può ritirare le proprie richieste. La pagina degli ospiti non ha audio né comandi di riproduzione.

Per impostazione predefinita gli ospiti possono cercare nella libreria condivisa, su YouTube Music, YouTube e SoundCloud. Tra i risultati online possono scegliere brani di durata fino a **15 minuti**. Quando non suona nulla, il server può preparare il primo risultato in anticipo. Per limitare gli ospiti alla libreria condivisa disattiva [[Guests can add any song]] nel pannello della festa.

[[New link]] invalida il vecchio link. Gli ospiti devono poter raggiungere il server. Con un [dominio tuo](access#domain) puoi invitare anche persone fuori dalla tua rete Tailscale.

## Dove suona la musica {#speakers}
::also casse festa, più telefoni insieme, riproduzione sincronizzata, riprodurre su tutti i dispositivi

In [[Speakers]] attiva uno o più dispositivi. Puoi scegliere tra telefoni, computer e [casse di casa](speakers) di tutti i partecipanti. Suonano tutti a tempo. Se nessuna cassa è attiva la musica va in pausa.

## Un dispositivo è fuori sincrono {#sync}
::also eco, ritardo, bluetooth fuori sincrono, sincronizzare, ritardo audio, latenza, regolare a orecchio

Il Bluetooth introduce un ritardo che nessun programma può misurare. Correggilo una volta per dispositivo.

1. Metti i dispositivi uno accanto all’altro e premi [[Match by ear]] (sincronizza a orecchio). Tutti emettono un tic nello stesso istante.
2. Se senti un doppio tic, regola [[Sound delay of this device]] sul dispositivo in ritardo finché senti un tic solo. Con il Bluetooth il ritardo è di solito tra 100 e 300 ms.
3. Premi [[Done]] (fine). La musica riprende.

Le casse del bridge e l’app per iPhone non emettono il tic. Per queste usa il cursore mentre ascolti la musica. Chromecast, Sonos e DLNA sono meno precisi di telefoni e computer.

## Da sapere {#rules}
::also brani privati festa, riproduzione casuale festa, fine festa, smart shuffle

- Se tocchi un brano lo aggiungi alla coda, senza mai sostituirla.
- Riproduzione casuale, ripetizione e dissolvenza incrociata valgono per la festa. Le tue impostazioni restano invariate.
- Le tue [importazioni private](private#limits) restano fuori dalla coda iniziale. I brani in prestito dalla ricerca o dalla radio possono entrare. Se aggiungi tu un brano privato di YouTube o SoundCloud, Homejam ne crea una copia condivisa per la festa. I file privati caricati da te restano esclusi.
- Ogni brano conta come ascolto per tutti i partecipanti con un account.
- Durante la festa non sono disponibili la radio e la riproduzione casuale intelligente.
- La festa termina dopo 12 ore senza musica e resta attiva anche se riavvii il server.
