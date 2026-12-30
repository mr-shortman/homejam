---
title: Il pannello di amministrazione
description: Tutto quello che trovi in Settings → Admin.
also: amministrazione, pagina admin, gestire server, pannello di controllo
source: 0cc709756dd3
---
Solo gli amministratori vedono [[Settings → Admin]], nel browser e nell’app desktop.

![Il pannello di amministrazione con utenti, inviti e spazio su disco](admin)

## Le sezioni {#sections}
::also utenti, spazio occupato, tutte le importazioni, ultimo backup, versione yt-dlp

| Sezione | A cosa serve |
|---|---|
| [[Users]] | [Gestire i ruoli ed eliminare utenti](accounts#remove) |
| [[Invites]] | [Creare e revocare link](accounts#invite) |
| [[Storage]] | Vedere quanto spazio occupano audio, copertine, database e backup e quanto ne resta libero |
| [[Nodes and backups]] | Collegare i [nodi](nodes), limitare la banda in uscita e lo spazio sul server, salvare la [chiave di backup](backup#nodes) e controllare i progressi |
| [[Music folders]] | [Attivare le cartelle](folders) e cercare modifiche |
| [[Library of another server]] | [Unire due server](merge-servers) |
| [[Sound analysis]] | Controllare gli [analizzatori](analyzer) e i loro progressi |
| **yt-dlp** | Vedere la versione del componente che legge YouTube e la data dell’ultimo download riuscito |
| [[Cookies]] | Vedi sotto |
| [[All imports]] | Vedere i download di tutti gli utenti, esclusi quelli privati |

Se in [[Storage]] vedi [[Calculating…]], il server sta calcolando le dimensioni delle cartelle in background. I valori compaiono da soli. Un punto rosso sulle impostazioni e un avviso nella pagina iniziale segnalano agli amministratori i [problemi dei nodi](backup#nodes).

## cookies.txt per YouTube {#cookies}
::also controllo bot youtube, accedi per confermare che non sei un bot, sign in to confirm you're not a bot, limiti di età, caricare cookie, formato netscape, esportare cookie

Alcuni video sono disponibili solo dopo l’accesso. Vale per quelli con limiti di età o per tutti se YouTube scambia il server per un bot. In questi casi aiutano i cookie di un account YouTube.

:::warning Usa un account di cui puoi fare a meno
YouTube potrebbe bloccare un account usato da un server. Crea un nuovo account Google solo per questo.
:::

1. Apri una **finestra privata** nel browser e accedi a YouTube con quell’account.
2. Esporta i cookie di youtube.com con un’estensione che scriva in formato Netscape, per esempio «Get cookies.txt LOCALLY».
3. Chiudi la finestra privata senza uscire dall’account, altrimenti i cookie non saranno più validi.
4. Carica il file da [[Settings → Admin → Cookies → Upload cookies.txt]].

I download in attesa ripartono subito. Se dopo qualche settimana ricompare la verifica, esporta nuovi cookie.
