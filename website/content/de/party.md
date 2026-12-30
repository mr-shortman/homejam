---
title: Partys
description: Alle teilen sich eine Warteschlange, und jedes Gerät kann Lautsprecher sein.
also: zusammen hören, gemeinsam hören, group session, jam, gäste, freunde, multiroom, gemeinsame warteschlange
source: 70c1d51c8606
---
Starte eine Party in der Liste der Geräte: der Geräte-Knopf am Player, dann [[Party starten]]. Sie beginnt mit deiner Warteschlange. Wenn sie endet, ist deine eigene unverändert wieder da.

![Eine Party mit ihrer Warteschlange und den Leuten](party)

## Wer kann mitmachen? {#who}
::also freunde einladen, intern, öffentliche party, gastgeber

- **[[Nur Eingeladene]]:** Du wählst unter [[Leute einladen]] Nutzer dieses Servers. Sie sehen die Einladung in ihrer App.
- **[[Auch Gäste mit dem Link]]:** alle mit dem Link oder QR-Code, ohne Konto. Das kannst du später ändern.

Alle mit Konto können weitere Nutzer einladen, Songs hinzufügen, überspringen und umsortieren. Nur der Gastgeber entfernt Leute, öffnet die Party für Gäste und beendet sie. Geht er, übernimmt, wer am längsten dabei ist.

## Einen Song aus dem Netz hinzufügen {#online}
::also party online suchen, youtube, soundcloud, jetzt spielen, lädt, song übersprungen, party warteschlange

Tippe auf einen [Suchtreffer](search#song) oder einen Song unter [Entdecken](explore). Auch aus einem Album kommt nur dieser Song in die Warteschlange. Du siehst ihn dort sofort. Solange er lädt, kann der nächste fertige Song vorziehen. Scheitert der Download, verschwindet der Song und wer ihn hinzugefügt hat, erfährt den Grund. In der Party können bis zu 1000 Songs warten.

Soll die Musik gleich wechseln, nimm die Abspieltaste neben dem Online-Treffer oder [[Jetzt für alle spielen]] im Songmenü. Bis der neue Song bereit ist, läuft der bisherige weiter. Springt jemand inzwischen zum nächsten Song, verfällt der Wunsch.

Neue Songs sind für etwa **48 Stunden** geliehen und bleiben, solange sie in einer Warteschlange stehen. Durch ein Like, [[Behalten]] oder das Hinzufügen zu einer Playlist kommt der Song in die **gemeinsame** Bibliothek, auch wenn du sonst privat importierst. Mit einem eigenen privaten Import bekommst du eine separate Kopie.

## Gäste ohne Konto {#guests}
::also qr-code, party link, gastseite, fünf songs, gäste einschränken, nur bibliothek

Öffne [[Link und QR-Code zeigen]]. Bis zu **100 Gäste** können mitmachen. Jeder sieht, was läuft, darf **5 Songs gleichzeitig** in der Warteschlange haben und eigene Wünsche zurücknehmen. Auf der Gastseite gibt es weder Ton noch eine Steuerung für die Wiedergabe.

Gäste können zunächst die gemeinsame Bibliothek, YouTube Music, YouTube und SoundCloud durchsuchen. Online dürfen sie Treffer mit bis zu **15 Minuten** Länge auswählen. Läuft gerade nichts, kann der Server schon den ersten Treffer vorbereiten. Schalte in der Party [[Gäste dürfen jeden Song hinzufügen]] aus, um Gäste auf die gemeinsame Bibliothek zu beschränken.

[[Neuer Link]] macht den alten Link ungültig. Gäste müssen deinen Server erreichen können. Mit einer [eigenen Domain](access#domain) können auch Leute außerhalb deines Tailscale-Netzes mitmachen.

## Wo die Musik spielt {#speakers}
::also party lautsprecher, mehrere handys gleichzeitig, synchron abspielen, auf allen geräten

Schalte unter [[Lautsprecher]] ein Gerät oder mehrere ein: Handys, Rechner und [Lautsprecher zu Hause](speakers) von allen in der Party. Sie spielen alle im Takt. Ohne Lautsprecher pausiert die Musik.

## Ein Gerät ist nicht im Takt {#sync}
::also echo, verzögerung, bluetooth verzögerung, synchronisieren, tonverzögerung, latenz, nach gehör abgleichen

Bluetooth bringt eine Verzögerung mit, die kein Programm messen kann. Korrigiere sie einmal pro Gerät:

1. Leg die Geräte nebeneinander und drücke [[Nach Gehör abgleichen]]. Alle ticken gleichzeitig.
2. Hörst du ein doppeltes Ticken, schieb [[Tonverzögerung dieses Geräts]] an dem, das zu spät ist, bis es wie eines klingt. Bei Bluetooth sind es meist 100 bis 300 ms.
3. Drücke [[Fertig]]. Die Musik geht weiter.

Lautsprecher der Bridge und die iPhone-App ticken nicht, nimm für sie den Regler, während Musik läuft. Chromecast, Sonos und DLNA sind weniger genau als Handys und Rechner.

## Gut zu wissen {#rules}
::also private songs in party, zufall in party, party endet, smart shuffle

- Ein Tipp auf einen Song reiht ihn ein und ersetzt nie die Warteschlange.
- Zufall, Wiederholung und Überblenden gehören zur Party, deine eigenen Einstellungen bleiben.
- Deine [privaten Importe](private#limits) bleiben beim Start außen vor. Geliehene Songs aus Suche oder Radio können mitkommen. Fügst du selbst einen privaten Song von YouTube oder SoundCloud hinzu, erstellt Homejam eine gemeinsame Partykopie. Private Uploads bleiben ausgeschlossen.
- Ein Song gilt für alle in der Party mit Konto als gehört.
- Radio und Smart Shuffle gibt es in einer Party nicht.
- Sie endet nach 12 Stunden ohne Musik und übersteht einen Neustart des Servers.
