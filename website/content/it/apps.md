---
title: Installare le app
description: Per browser, Android, iPhone, Linux e Windows.
also: installare app, app telefono, scaricare app, client
source: 5130b967e1df
---
Sul server, `./setup.sh apps` ti guida e mostra un codice QR per il telefono. Per tutte le app i primi due passaggi sono gli stessi. Inserisci **l’indirizzo del server**, poi **accedi**. Se usi Tailscale, prima aggiungi il dispositivo alla tailnet.

## Quale scegliere? {#compare}
::also confronto, differenze tra app, cosa può fare l’app

| | Browser | Desktop | Android | App per iPhone |
|---|---|---|---|---|
| Riproduzione, ricerca, playlist, radio, Esplora, feste | ✓ | ✓ | ✓ | ✓ |
| Ascolto offline | ✓ | ✓ | ✓ | ✓ |
| Download anche ad app chiusa | – | – | ✓ | ✓ |
| Dissolvenza incrociata | ✓, tranne su iPhone | ✓ | ✓ | ✓ |
| Caricare file, verificare le importazioni da Spotify | ✓ | ✓ | – | – |
| Tagliare brani, cambiarne la fonte | ✓ | ✓ | – | – |
| Inviti, amministrazione, configurazione delle casse | ✓ | ✓ | – | – |
| Leggere CD audio | – | Linux | – | – |
| Usare un brano come suoneria | – | – | ✓ | – |

Per le funzioni che mancano nell’app sul telefono basta un tocco per aprire il browser.

## Browser {#browser}
::also pwa, installare app web, chrome, firefox, safari, edge, mac, macos, aggiungere alla schermata home

Apri l’indirizzo del server e hai finito. Se vuoi un’app con una finestra e un’icona tutte sue, segui queste indicazioni.

- **Chrome ed Edge.** Scegli [[Settings → Offline → Install app]] (installa app).
- **Safari su Mac.** Scegli File → Aggiungi al Dock.
- **iPhone e iPad.** Vedi sotto.

## Android {#android}
::also apk, installare apk, origini sconosciute, play store, aggiornamento android

Serve Android 8 o successivo. L’app non è nel Play Store, la scarichi dal tuo server.

1. Apri l’indirizzo del server nel browser del telefono e accedi.
2. Vai su [[Settings → Offline]] e scarica il file sotto [[Android app]].
3. Apri il file e autorizza il browser a installarlo.

In seguito l’app si aggiorna da sola dal server. Vedrai un avviso in cima alla home. Nelle impostazioni manca il download? Il server non distribuisce ancora l’app. Esegui `./setup.sh apps android` sul server o scarica [Homejam.apk](https://github.com/mr-shortman/homejam/releases/download/android/Homejam.apk) da GitHub.

## iPhone e iPad {#iphone}
::also ios, aggiungere a home, safari, app store, schermata home, ipa, sideload, iloader

Per la maggior parte delle persone l’app web è la scelta giusta.

1. Apri l’indirizzo del server in **Safari** e accedi.
2. Tocca **Condividi**, poi **Aggiungi alla schermata Home**.

La musica continua anche con lo schermo bloccato e puoi conservarla offline. Per i limiti di iOS, l’app web non può applicare la dissolvenza incrociata né regolare il volume in autonomia. Tra due brani potrebbe esserci una brevissima pausa.

:::details L’app nativa
C’è anche un’app nativa con dissolvenza incrociata, riproduzione senza pause e download in background. Per installarla fuori dall’App Store, Apple richiede qualche passaggio in più. Devi usare un cavo e ripetere l’operazione ogni settimana perché la firma di un account Apple gratuito scade dopo **7 giorni**. Serve iOS 26 o successivo.

1. Installa [iloader](https://github.com/nab138/iloader/releases) e `usbmuxd` sul computer. Collega l’iPhone sbloccato e tocca «Autorizza» quando ti chiede se vuoi autorizzare il computer.
2. Scarica `homejam.ipa` da GitHub in Actions → «iOS app» → ultima esecuzione. Devi accedere a GitHub.
3. In iloader accedi con un account Apple e importa il file. Usa sempre lo stesso account e non eliminare l’app prima di aggiornarla, così mantieni la sessione e i download.
4. La prima volta, sull’iPhone vai in Impostazioni → Generali → VPN e gestione dispositivo e autorizza l’account. Poi in Impostazioni → Privacy e sicurezza attiva la modalità sviluppatore.

Se iloader continua a cercare i dispositivi, chiudilo, scollega l’iPhone, esegui `sudo systemctl restart usbmuxd`, sblocca l’iPhone e ricollegalo.
:::

## Linux {#linux}
::also appimage, arch, pacman, cachyos, ubuntu, debian, fedora, area di notifica, avvio automatico

`./setup.sh apps computer` installa la versione giusta e inserisce l’indirizzo del server. Se preferisci fare a mano, scegli la tua distribuzione.

:::tabs
== Arch e derivate
Le versioni pubblicate su GitHub formano un repository pacman. Per rendere attendibile la sua chiave, esegui questi comandi una sola volta.

```sh
curl -fLO https://github.com/mr-shortman/homejam/releases/latest/download/homejam.asc
sudo pacman-key --add homejam.asc
sudo pacman-key --lsign-key FDCF8880D79252300C90E5B1554D607D171A7447
```

Aggiungi queste righe alla fine di `/etc/pacman.conf` ed esegui `sudo pacman -Syu homejam`. Gli aggiornamenti arriveranno insieme a quelli del sistema.

```ini title="/etc/pacman.conf"
[homejam]
SigLevel = Required
Server = https://github.com/mr-shortman/homejam/releases/latest/download
```
== Altre distribuzioni
Scarica l’[AppImage](https://github.com/mr-shortman/homejam/releases/latest/download/Homejam-x86_64.AppImage), rendila eseguibile e avviala.

```sh
chmod +x Homejam-x86_64.AppImage
./Homejam-x86_64.AppImage
```

Scarica le nuove versioni da sola e sostituisce il proprio file alla chiusura, quindi tienila in una cartella in cui puoi scrivere.
:::

## Windows {#windows}
::also exe, smartscreen, pc protetto da windows, autore sconosciuto

Scarica e avvia [Homejam-Setup.exe](https://github.com/mr-shortman/homejam/releases/latest/download/Homejam-Setup.exe). Il file non è firmato, quindi Windows mostra un avviso. Scegli **Ulteriori informazioni** → **Esegui comunque**. Non servono privilegi di amministratore. Per aggiornare scarica e avvia di nuovo il file.

## L’app desktop nell’uso quotidiano {#desktop}
::also area di notifica, chiudere finestra, tasti multimediali, avvio automatico, ridurre a icona, uscire, icona mancante gnome

- **Se chiudi la finestra** la musica continua. Per uscire scegli **Quit** nel menu dell’area di notifica o premi [k:Ctrl+Q].
- **I tasti multimediali** della tastiera funzionano anche quando l’app è in background.
- **Avvio automatico.** Attiva [[Settings → Devices → Start when you log in]]. Così il computer è sempre disponibile come [dispositivo](devices).
- **GNOME** mostra le icone nell’area di notifica solo con l’estensione «AppIndicator and KStatusNotifierItem Support». Senza l’estensione, avvia di nuovo l’app per riaprire la finestra.

## Inviare un link a Homejam {#share}
::also menu condivisione, pannello condivisione, comando rapido, siri, inviare link da youtube, token

::apps web, android, iphone

Hai trovato qualcosa nell’app YouTube? Condividilo direttamente con la tua libreria.

- **Android.** Scegli Condividi → Homejam, con l’app Android o con l’app web installata.
- **iPhone.** Crea un comando rapido personalizzato. [[Settings → Import and export → Share from the iPhone]] crea un token e ti guida passo passo nella creazione del comando rapido. Il token permette solo di importare.
