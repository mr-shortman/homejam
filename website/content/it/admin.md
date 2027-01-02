---
title: Il pannello di amministrazione
description: Tutto quello che trovi in Settings → Admin.
also: amministrazione, pagina admin, gestire server, pannello di controllo
source: a2d534ec2b03
---
Solo gli amministratori vedono [[Settings → Admin]], nel browser e nell’app desktop. Le app per telefono ti portano lì dalle loro impostazioni.

![La panoramica del pannello di amministrazione](admin)

## Le pagine {#sections}
::also utenti, spazio occupato, tutte le importazioni, ultimo backup, versione yt-dlp, panoramica

| Pagina | A cosa serve |
|---|---|
| [[Overview]] | Vedere cosa richiede attenzione, come sta il server e quanto spazio resta libero |
| [[Users and invites]] | [Creare e revocare link](accounts#invite), [gestire i ruoli ed eliminare utenti](accounts#remove) |
| [[Music]] | [Attivare le cartelle musicali](folders) e [unire due server](merge-servers) |
| [[Downloads]] | Vedere quando è riuscito l’ultimo download, la versione di yt-dlp, che legge YouTube, i [cookie](#cookies) e [[All imports]], cioè i download di tutti gli utenti, esclusi quelli privati |
| [[Nodes and backups]] | Collegare i [nodi](nodes), limitare la banda in uscita e lo spazio sul server, salvare la [chiave di backup](backup#nodes) e controllare i progressi |
| [[Sound analysis]] | Controllare gli [analizzatori](analyzer) e i loro progressi |

La panoramica comincia con [[Needs your attention]] (richiede attenzione). Qui trovi un nodo con un problema, un disco quasi pieno, una cartella musicale che non si può leggere o una chiave di backup non ancora salvata. Altrimenti c’è scritto [[Everything is fine]] (tutto a posto).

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
4. Carica il file da [[Settings → Admin → Downloads → Upload cookies.txt]].

I download in attesa ripartono subito. Se dopo qualche settimana ricompare la verifica, esporta nuovi cookie.
