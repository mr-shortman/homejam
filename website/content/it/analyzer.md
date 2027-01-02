---
title: Configurare l’analizzatore
description: Un computer più potente ascolta ogni brano una volta. Poi puoi cercare per atmosfera e suono.
also: analisi audio, modello ia, mulan, moss, gpu, configurare ricerca per suono
source: ca3bb23c5dbd
---
L’analizzatore permette di usare la [ricerca per suono](sound-search), «Sounds similar» (suono simile), la [riproduzione casuale intelligente](player#smart-shuffle) e le [atmosfere della radio](radio#mood). Basta accendere il computer quando ci sono nuovi brani. Tutto resta sui tuoi computer, sia la musica sia i testi delle ricerche.

## Processore o scheda grafica? {#compare}
::also requisiti analizzatore, nvidia, cuda, vram, quanto dura l’analisi, cpu o gpu

| | Processore | Scheda NVIDIA con 12 GB |
|---|---|---|
| Cosa riconosce | Generi, strumenti, energia | Anche atmosfere, situazioni e temi dei testi |
| Tempo per brano | Circa 7 secondi su un PC veloce | Circa 10 secondi, ma trovi il brano già dopo il primo secondo |
| Memoria | 6 GB | 8 GB e 10,3 GB sulla scheda |
| Download al primo avvio | Circa 5 GB | Circa 23 GB |

Per il programma servono altri 10 GB di spazio su disco. Non c’è un’immagine pronta per ARM, quindi usa un PC.

## Configurazione {#setup}
::also installare analizzatore, aggiungere analizzatore, nvidia container toolkit

Se usi una scheda grafica, installa prima [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html). Poi esegui questi comandi sul computer più potente.

```sh
curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
bash setup.sh analyzer
```

Lo script chiede l’indirizzo del server e le credenziali di un **amministratore** e verifica se può usare la scheda. Al primo avvio scarica i modelli. Poi puoi seguire l’avanzamento in [[Settings → Admin → Sound analysis]].

I nuovi brani hanno la precedenza, così li trovi entro un minuto. Per descrivere una grande libreria già esistente ci vuole una notte.

## Uso quotidiano {#daily}
::also fermare analizzatore, analizzatore lento, giochi, gpu occupata, thread, priorità bassa

Puoi fermarlo quando vuoi. Riprenderà da dove si è interrotto. Gira a bassa priorità. Se un gioco ha bisogno della scheda, l’analizzatore aspetta e riprova ogni cinque minuti.

| Variabile | Valore predefinito | Significato |
|---|---|---|
| `DEVICE` | `cpu` | `cuda` per la scheda grafica |
| `THREADS` | `4` | Quanti thread del processore può usare |
| `DESCRIPTIONS` | Attivo | Con `off` escludi il modello grande che scrive le descrizioni |
| `SERVER_URL` | Obbligatorio | Indirizzo del server |
| `ANALYZER_TOKEN` | Obbligatorio | Token ottenuto da [[Settings → Admin → Sound analysis → Add analyzer]] |

`./setup.sh logs analyzer` mostra l’avanzamento e il tempo rimanente.

## Anche il server ha bisogno di memoria {#server-memory}
::also sound_search false, poca memoria, 2 gb raspberry

Quando qualcuno cerca con una descrizione, al server servono fino a 2 GB per alcuni minuti. Con meno di 4 GB, `setup.sh` disattiva questa ricerca. «Sounds similar», la riproduzione casuale intelligente e le atmosfere funzionano comunque.

:::details Configurazione manuale
[[Settings → Admin → Sound analysis → Add analyzer]] mostra un token e un file Compose pronto all’uso, entrambi una sola volta. In alternativa, con i file del repository usa queste impostazioni.

```sh title=".env"
COMPOSE_FILE=compose.analyzer.yaml:compose.analyzer-gpu.yaml   # Ometti il secondo file se usi il processore
SERVER_URL=https://music.example.com
ANALYZER_TOKEN=bn_...
DEVICE=cuda
```
:::
