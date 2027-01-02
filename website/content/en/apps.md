---
title: Get the apps
description: For the browser, Android, iPhone, Linux and Windows.
also: install app, phone app, download app, client
---
`./setup.sh apps` on the server guides you and shows a QR code for the phone. Every app starts with the same two steps: the **address of your server**, then your **login**. With Tailscale the device has to be in the tailnet first.

## Which one? {#compare}
::also comparison, differences between apps, what can the app do

| | Browser | Desktop | Android | iPhone app |
|---|---|---|---|---|
| Play, search, playlists, radio, Explore, party | ✓ | ✓ | ✓ | ✓ |
| Listen offline | ✓ | ✓ | ✓ | ✓ |
| Downloads go on while it is closed | – | – | ✓ | ✓ |
| Crossfade | ✓, not on iPhone | ✓ | ✓ | ✓ |
| Upload files, review Spotify imports | ✓ | ✓ | – | – |
| Cut songs, change their source | ✓ | ✓ | – | – |
| Invites, administration, set up speakers | ✓ | ✓ | – | – |
| Read audio CDs | – | Linux | – | – |
| Song as a ringtone | – | – | ✓ | – |

What a phone app cannot do is one tap away: it opens the browser for that.

## Browser {#browser}
::also pwa, install web app, chrome, firefox, safari, edge, mac, macos, add to home screen

Open the address of your server. That is all. To make it an app with its own window and icon:

- **Chrome, Edge:** [[Settings → Offline → Install app]]
- **Safari on a Mac:** File → Add to Dock
- **iPhone and iPad:** see below

## Android {#android}
::also apk, install apk, unknown sources, play store, android update

Android 8 or newer. The app is not in the Play Store, it comes from your own server.

1. Open the address of your server in the browser of the phone and log in.
2. [[Settings → Offline]], then the download under [[Android app]].
3. Open the file and allow the browser to install it.

Later the app updates itself from your server: a hint appears on top of the home page. Is there no download in the settings? Then the server does not hand it out yet: run `./setup.sh apps android` there, or take [Homejam.apk](https://github.com/mr-shortman/homejam/releases/download/android/Homejam.apk) from GitHub.

## iPhone and iPad {#iphone}
::also ios, add to home screen, safari, app store, home screen, ipa, sideload, iloader

For most people the web app is right:

1. Open the address of your server in **Safari** and log in.
2. Tap **Share**, then **Add to Home Screen**.

It also plays with the screen locked, and it can keep music offline. Because of rules of iOS it cannot crossfade or set its own volume, and there may be a tiny gap between two songs.

:::details The native app
There is also a native app with crossfade, gapless playback and downloads in the background. Apple allows it without the App Store only with some effort: you install it by cable, and because the signature of a free Apple account ends after **7 days**, you repeat that every week. It needs iOS 26 or newer.

1. Install [iloader](https://github.com/nab138/iloader/releases) and `usbmuxd` on the computer. Connect the unlocked iPhone and tap "Trust This Computer".
2. Load `homejam.ipa` from GitHub: Actions → "iOS app" → newest run. This needs a GitHub login.
3. In iloader sign in with an Apple account and import the file. Always take the same account and do not delete the app before an update, then your login and downloads stay.
4. The first time, on the iPhone: Settings → General → VPN & Device Management → trust the account, and Settings → Privacy & Security → switch on Developer Mode.

If iloader keeps loading devices: close it, unplug the iPhone, `sudo systemctl restart usbmuxd`, unlock the iPhone and connect it again.
:::

## Linux {#linux}
::also appimage, arch, pacman, cachyos, ubuntu, debian, fedora, tray, autostart

`./setup.sh apps computer` installs the right version and enters the address of your server. By hand:

:::tabs
== Arch and relatives
The releases on GitHub are a pacman repository. Trust its key once:

```sh
curl -fLO https://github.com/mr-shortman/homejam/releases/latest/download/homejam.asc
sudo pacman-key --add homejam.asc
sudo pacman-key --lsign-key FDCF8880D79252300C90E5B1554D607D171A7447
```

Add this to the end of `/etc/pacman.conf` and run `sudo pacman -Syu homejam`. Updates then come with those of the system.

```ini title="/etc/pacman.conf"
[homejam]
SigLevel = Required
Server = https://github.com/mr-shortman/homejam/releases/latest/download
```
== Other distributions
Load the [AppImage](https://github.com/mr-shortman/homejam/releases/latest/download/Homejam-x86_64.AppImage), make it executable and start it:

```sh
chmod +x Homejam-x86_64.AppImage
./Homejam-x86_64.AppImage
```

It loads new versions by itself and replaces its file when it quits, so keep it in a folder you may write to.
:::

## Windows {#windows}
::also exe, smartscreen, windows protected your pc, unknown publisher

Load and start [Homejam-Setup.exe](https://github.com/mr-shortman/homejam/releases/latest/download/Homejam-Setup.exe). It is not signed, so Windows warns you: **More info** → **Run anyway**. It needs no administrator. For an update load and start it again.

## The desktop app every day {#desktop}
::also tray, close window, media keys, autostart, minimize, quit, gnome tray icon missing

- **Closing the window** keeps the music playing. **Quit** is in the tray menu, or [k:Ctrl+Q].
- **Media keys** of the keyboard work, also in the background.
- **Autostart:** [[Settings → Devices → Start when you log in]]. The computer is then always there as a [device](devices).
- **GNOME** shows tray icons only with the extension "AppIndicator and KStatusNotifierItem Support". Without it, start the app again to get the window back.

## Share a link to Homejam {#share}
::also share menu, share sheet, shortcut, siri shortcut, send link from youtube, token

::apps web, android, iphone

Found something in the YouTube app? Share it straight to your library.

- **Android:** Share → Homejam, from the app or the installed web app.
- **iPhone:** with a shortcut of your own. [[Settings → Import and export → Share from the iPhone]] creates a token and shows how to build the shortcut, step by step. The token can only import, nothing else.
