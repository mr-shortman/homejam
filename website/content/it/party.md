---
title: Feste
description: Tutti condividono la stessa coda e ogni dispositivo può fare da cassa.
also: ascoltare insieme, sessione di gruppo, jam, ospiti, amici, multiroom, coda condivisa
source: 8d9f8af05736
---
Avvia una festa dall’elenco dei dispositivi. Tocca il pulsante dei dispositivi sul lettore, poi [[Start a party]] (avvia una festa). La festa parte con la tua coda. Quando finisce, ritrovi la tua coda com’era prima.

![Una festa con la coda e i partecipanti](party)

## Chi può partecipare? {#who}
::also invitare amici, interna, festa pubblica, organizzatore

- **[[Only invited people]]** (solo su invito). Scegli gli utenti del server in [[Invite people]]. Vedranno l’invito nell’app.
- **[[Also guests with the link]]** (anche ospiti con il link). Entra chiunque abbia il link o il codice QR, anche senza account. Puoi cambiare questa impostazione in seguito.

Tutti i partecipanti possono aggiungere e saltare brani e modificare la coda. Solo chi organizza la festa può rimuovere persone, aprire la festa agli ospiti e concluderla. Se l’organizzatore esce, il ruolo passa a chi partecipa da più tempo.

## Ospiti senza account {#guests}
::also codice qr, link festa, pagina ospiti, cinque brani, non serve account

Con [[Show link and QR code]] mostri un codice da scansionare. Gli ospiti aprono una pagina essenziale dove vedono cosa sta suonando, cercano nella libreria condivisa e possono avere fino a **5 brani in attesa**. Non sentono la musica sul telefono e non possono modificare i brani degli altri.

Con [[New link]] invalidi il vecchio link, per esempio se ha girato troppo. Gli ospiti devono poter raggiungere il server, quindi serve un [dominio tuo](access#domain). Con Tailscale non funziona.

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
- Nessuno può riprodurre [brani privati](private), nemmeno chi li possiede.
- Ogni brano conta come ascolto per tutti i partecipanti con un account.
- Durante la festa non sono disponibili la radio e la riproduzione casuale intelligente.
- La festa termina dopo 12 ore senza musica e resta attiva anche se riavvii il server.
