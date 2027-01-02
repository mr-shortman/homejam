---
title: Account e inviti
description: Il primo account, gli altri utenti, le password e gli accessi.
also: utente, utenti, famiglia, amici, più utenti
source: e92c43824ae1
---
## Il primo account {#first}
::also codice di configurazione, link iniziale, account amministratore, creare admin, link perso

Diventa **amministratore**. Lo crea per te `setup.sh`, oppure lo script ti mostra un link con un codice. Se il server è già su internet, il codice impedisce che un estraneo arrivi prima di te. Hai perso il link?

```sh
./setup.sh link
```

## Invitare qualcuno {#invite}
::also invitare un amico, aggiungere qualcuno, link di invito, aggiungere utente, creare account, registrarsi, invito scaduto, codice qr

Senza invito non entra nessuno. Se sei amministratore hai due possibilità.

- Nell’app vai su [[Settings → Admin → Users and invites → Create invite]] (crea invito). Invia il link o fai scansionare il codice QR all’altra persona.
- Sul server esegui `./setup.sh invite`.

Ogni link permette di creare **un solo** account e vale **7 giorni**. Con [[Revoke]] puoi revocarlo prima. Se usi Tailscale, l’altra persona deve prima entrare nella tua tailnet.

Il nome utente deve avere da 3 a 32 caratteri. Puoi usare lettere, cifre, `_`, `.` e `-`. La password deve avere almeno 10 caratteri.

## Chi vede cosa {#sharing}
::also permessi, diritti, gli altri vedono la mia musica, libreria condivisa, privacy tra utenti

| In comune con tutti | Solo per te |
|---|---|
| La libreria con brani, album e artisti | «Mi piace», album preferiti, cronologia, coda e radio |
| Dettagli, copertine e tagli dei brani condivisi. Le modifiche valgono per tutti | Le tue playlist finché non le [condividi](playlists#share) |
| | [Brani privati](private) |
| | Impostazioni e dispositivi personali |

Tutti possono correggere un brano condiviso. Solo chi l’ha importato e gli amministratori possono eliminarlo.

## Cambiare la password {#password}
::also nuova password, cambiare password, modifica password

Vai su [[Settings → Account → Password]]. Tutte le altre sessioni si chiudono, quindi dovrai accedere di nuovo sugli altri dispositivi.

## Password dimenticata {#forgot}
::also reimpostare password, ho dimenticato la password, accesso bloccato, password amministratore persa

Non c’è un link «Password dimenticata?» perché il server non può inviare email. Finché hai una sessione aperta su un dispositivo, lì la tua musica è al sicuro, ma per cambiare la password serve quella vecchia. L’unica soluzione è chiedere a un amministratore di eliminare l’account e inviarti un nuovo invito. I brani condivisi restano, ma perdi playlist, «Mi piace», cronologia e brani privati dell’account.

Se è l’unico account amministratore, non c’è modo di recuperarlo. Crea un secondo amministratore finché puoi.

## Vedere e chiudere le sessioni {#sessions}
::also sessioni attive, uscire ovunque, telefono perso, rubato, disconnettere dispositivo

In [[Settings → Account → Active sessions]] trovi tutti i browser e le app con una sessione aperta. Con [[Sign out]] puoi chiuderne una, per esempio su un telefono perso. Le sessioni scadono dopo 30 giorni di inattività e comunque dopo 90 giorni.

## Rimuovere un utente {#remove}
::also eliminare utente, cancellare account, nominare amministratore, cambiare ruolo

Vai su [[Settings → Admin → Users and invites]]. Qui puoi anche nominare un utente amministratore o togliergli il ruolo. Eliminando un account elimini anche playlist, «Mi piace», cronologia e brani privati di quell’account. I brani che ha aggiunto alla libreria condivisa restano e da quel momento solo gli amministratori possono eliminarli. Resta sempre almeno un amministratore.
