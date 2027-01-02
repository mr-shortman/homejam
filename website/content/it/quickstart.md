---
title: La tua prima serata
description: Da zero al primo brano sul telefono.
also: da dove comincio, iniziare, primi passi, guida, principianti
source: e06aacb80ac7
---
Ecco il percorso più breve. A ogni passaggio trovi il link alla pagina con i dettagli.

1. **Installa il server.** Su un computer Linux sempre acceso esegui questi comandi.

   ```sh
   curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh
   bash setup.sh
   ```

   Rispondi alle domande. Nel dubbio, accetta la proposta. [Come funziona l’installazione](server)

2. **Accedi.** Apri l’indirizzo che lo script mostra alla fine e accedi con l’account appena creato. Il primo account è quello di amministratore.

3. **Ascolta il primo brano.** Cerca un titolo e toccalo tra i risultati di [[On YouTube Music]]. Tocca il **più** accanto al titolo per tenerlo nella libreria. [Come funziona la ricerca](search)

4. **Porta con te le tue playlist.** Incolla nella ricerca il link a una playlist pubblica di Spotify. Homejam trova i brani e tu controlli che siano quelli giusti. [Importare da Spotify](spotify)

5. **Installa Homejam sul telefono.** `./setup.sh apps` mostra un codice QR. [Le app](apps)

6. **Invita qualcuno.** Con [[Settings → Admin → Users and invites → Create invite]] crei un link valido per un solo account. [Gestire gli account](accounts)

:::tip Da fare nella prima settimana
Configura un [backup](backup) su un altro disco o computer. Le istantanee giornaliere del database nella cartella dei dati escludono la musica.
:::

## Sette funzioni che possono sfuggirti {#tips}
::also suggerimenti, trucchi, funzioni nascoste, cose da sapere

- **Incolla un link in un punto qualsiasi** dell’app web, fuori da un campo di testo. Si apre la schermata di importazione con il link già inserito.
- **Trascina i file musicali** nella finestra per caricarli.
- **Scorri verso destra su un brano** sul telefono per aggiungerlo alla coda.
- **Premi due volte il pulsante della riproduzione casuale** in una playlist per aggiungere al mix [brani che ci stanno bene](player#smart-shuffle).
- **Metti «Mi piace» a un artista** per scaricare in automatico le sue [nuove uscite](home#subscribe).
- **Fai clic con il tasto destro** su un brano o una playlist sul computer per aprire il menu.
- **Descrivi un’atmosfera** invece di scrivere un nome. Con [[By sound]] nella pagina di ricerca puoi trovare «chitarra tranquilla intorno al falò».
