---
title: Installare il server
description: Due comandi, qualche domanda e ci sei.
also: come lo installo, come si installa, installazione, setup.sh, docker, come installo homejam
source: ee5c0002af67
---
## Due comandi {#commands}
::also comando per installare, download, curl, script

Sul computer che farà da server esegui questi comandi.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh
```

Scegli **Run the server** (avvia il server). Lo script installa Docker se manca, ti fa qualche domanda e avvia Homejam. Trovi i file in `~/homejam`, a meno che tu non indichi un’altra cartella. Da quel momento in poi fai tutto da lì con `./setup.sh`.

:::note È sicuro eseguire uno script preso da internet?
Se vuoi, prima leggilo con `less setup.sh`. Modifica solo la propria cartella, installa ciò che autorizzi e ti chiede il permesso prima di ogni operazione che richiede privilegi superiori.
:::

Lo script configura [PostgreSQL](database#local) e genera la password. Se il tuo server usa ancora SQLite, segui la [guida alla migrazione](database#upgrade).

## Le domande {#questions}
::also domande di setup, cosa rispondere, opzioni durante l’installazione

Premi [k:Enter] per accettare la risposta proposta.

| Domanda | Cosa significa |
|---|---|
| **How do you want to reach Homejam?** | Come vuoi collegarti al server dal telefono? [Confronta le opzioni](plan#address) |
| **Address** | Il tuo dominio, per esempio `music.example.com`. Con Tailscale lo script trova l’indirizzo da solo |
| **Folder for the database and the covers** | Cartella per database e copertine. Occupa poco spazio e conviene tenerla su un disco veloce. Con un solo disco va bene la proposta |
| **Folder for the music** | Cartella per la musica. Può essere la stessa o una su un [secondo disco più capiente](move#two-disks) |
| **More settings?** | Nelle altre impostazioni puoi scegliere un [database esterno](database#external) alla prima installazione. Puoi cambiare [cartelle di musica](folders), limiti dei download e ricerca per suono anche in seguito |
| **Create the admin account here?** | Vuoi creare qui l’account amministratore? Con sì lo crei subito, con no ricevi un link da aprire nel browser |
| **Offer the Android app from your server?** | Vuoi distribuire l’app Android dal tuo server? Se rispondi sì, i telefoni la trovano nelle impostazioni e si aggiornano da lì in automatico |
| **Play on speakers at home from this computer?** | Vuoi usare questo computer per ascoltare dalle casse di casa? Configura subito il [bridge](speakers). Puoi farlo anche dopo |
| **Search by sound: analyze the songs on this computer?** | Vuoi analizzare i brani su questo computer per la ricerca per suono? Solo per PC potenti. [Dettagli](analyzer) |

Alla fine lo script mostra l’indirizzo. Aprilo e accedi.

## Ha funzionato? {#check}
::also prova, verifica, healthy, stato

```sh
cd ~/homejam
./setup.sh status
```

Lo stato di `homejam` dovrebbe essere «healthy» (in buone condizioni). Poi riproduci un brano e salta da un punto all’altro. Se qualcosa non va, consulta [Risoluzione dei problemi](troubleshooting).

## Senza domande {#unattended}
::also installazione automatica, non interattiva, script, variabili di ambiente, ansible, --yes

Puoi dare ogni risposta con una variabile d’ambiente. Con `--yes` accetti i valori proposti per il resto.

```sh
ACCESS=caddy PUBLIC_URL=music.example.com HOMEJAM_DATA=/srv/homejam ./setup.sh server --yes
```

Per `ACCESS` scegli uno di questi valori.

| Valore | Modalità |
|---|---|
| `local` | Solo da questo computer, per fare una prova |
| `tailscale` | Tailscale |
| `caddy` | Dominio tuo con il Caddy incluso |
| `traefik` | Dominio tuo con Traefik già in esecuzione in Docker, altrimenti con quello incluso |
| `proxy` | Proxy tuo in Docker con `PROXY_NETWORK` e `TRUSTED_PROXIES` |
| `host` | Proxy tuo senza Docker |

Con `ADMIN_USER` e `ADMIN_PASSWORD` crei il primo account. Gli altri programmi dello stesso utente possono leggere la password in una variabile d’ambiente, quindi cambiala dopo l’installazione. Trovi tutte le variabili in [Configurazione](configuration).

## Prima fai una prova {#try}
::also demo, test, localhost, docker desktop, senza dominio

Scegli **Only try it out, on this computer** (solo una prova su questo computer). Homejam sarà disponibile su `http://localhost:8000`, senza dominio né HTTPS. I telefoni non possono raggiungerlo così. In seguito puoi passare a un’installazione vera e propria con `./setup.sh server` senza perdere la musica.

## Disinstallare Homejam {#remove}
::also disinstallazione, eliminare homejam, rimuovere container

```sh
./setup.sh remove
```

Il comando arresta e rimuove i container. Musica e impostazioni restano e lo script indica in quali cartelle si trovano. Eliminale a mano quando non ti servono più.
