---
title: Partys
description: Alle teilen sich eine Warteschlange, und jedes Gerät kann Lautsprecher sein.
also: zusammen hören, gemeinsam hören, group session, jam, gäste, freunde, multiroom, gemeinsame warteschlange
source: 8d9f8af05736
---
Starte eine Party in der Liste der Geräte: der Geräte-Knopf am Player, dann [[Party starten]]. Sie beginnt mit deiner Warteschlange. Wenn sie endet, ist deine eigene unverändert wieder da.

![Eine Party mit ihrer Warteschlange und den Leuten](party)

## Wer kann mitmachen? {#who}
::also freunde einladen, intern, öffentliche party, gastgeber

- **[[Nur Eingeladene]]:** Du wählst unter [[Leute einladen]] Nutzer dieses Servers. Sie sehen die Einladung in ihrer App.
- **[[Auch Gäste mit dem Link]]:** alle mit dem Link oder QR-Code, ohne Konto. Das kannst du später ändern.

Alle in der Party können Songs hinzufügen, überspringen und die Warteschlange ändern. Nur der Gastgeber entfernt Leute, öffnet die Party für Gäste und beendet sie. Geht er, übernimmt, wer am längsten dabei ist.

## Gäste ohne Konto {#guests}
::also qr-code, party link, gastseite, fünf songs, kein konto nötig

[[Link und QR-Code zeigen]] öffnet einen Code zum Scannen. Gäste bekommen eine kleine Seite: Sie sehen, was läuft, durchsuchen die gemeinsame Bibliothek und reihen bis zu **5 wartende Songs** ein. Auf ihrem Handy hören sie nichts, und Songs von anderen können sie nicht ändern.

[[Neuer Link]] macht den alten unbrauchbar, etwa wenn er zu weit herumging. Gäste müssen deinen Server erreichen. Das geht also mit einer [eigenen Domain](access#domain), nicht mit Tailscale.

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
- [Private Songs](private) lassen sich nicht abspielen, auch nicht von ihrem Besitzer.
- Ein Song gilt für alle in der Party mit Konto als gehört.
- Radio und Smart Shuffle gibt es in einer Party nicht.
- Sie endet nach 12 Stunden ohne Musik und übersteht einen Neustart des Servers.
