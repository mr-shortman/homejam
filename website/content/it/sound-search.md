---
title: Ricerca per suono
description: Descrivi un’atmosfera, un luogo o uno strumento e trova i brani che fanno al caso tuo.
also: cercare per atmosfera, descrivere musica, ricerca ia, suono simile, brani simili, ricerca semantica
source: f4e9eb4e7945
---
::apps web, desktop, android, iphone

## Descrivi cosa vuoi ascoltare {#describe}
::also per suono, esempi, ricerca per umore, cercare una sensazione

Nella pagina di ricerca passa da [[By name]] (per nome) a [[By sound]] (per suono) e scrivi una frase in inglese o in tedesco.

- [[Driving alone at night in the rain]] (al volante da soli di notte sotto la pioggia)
- [[Angry street rap with a hard bass]] (rap di strada arrabbiato con bassi potenti)
- [[Calm acoustic guitar at a campfire]] (chitarra acustica tranquilla intorno a un falò)

Per primi compaiono i brani della tua libreria che corrispondono meglio alla descrizione. La ricerca non si estende a YouTube.

## Brani dal suono simile {#similar}
::also sounds similar, brani simili, altri come questo

Con [[Sounds similar]] nel menu di un brano trovi quelli che gli somigliano di più nella tua libreria. Funziona anche se la ricerca per descrizione è disattivata.

## Correggere una descrizione {#description}
::also analisi, modificare descrizione, genere sbagliato, atmosfera sbagliata

::apps web, desktop

Se usa una scheda grafica, l’analizzatore scrive un breve testo su ogni brano, con genere, atmosfera, strumenti e situazioni a cui si adatta. Ogni tanto sbaglia. Con [[Edit → Analysis]] nel menu del brano puoi leggere il testo e scriverne uno migliore, che da quel momento vale per tutti. Con [[Restore]] ripristini quello precedente.

## Se non funziona {#problems}
::also nessun brano ancora analizzato, disattivata, non analizzato, manca ricerca per suono

| Cosa vedi | Cosa significa |
|---|---|
| «Nessun brano è stato ancora analizzato» | Un amministratore deve prima configurare un [analizzatore](analyzer) |
| «Analisi dei brani in corso» | La ricerca si attiva da sola appena l’analizzatore invia il componente che interpreta i testi |
| «La ricerca per suono è disattivata» | Il server ha poca memoria. Puoi attivare la ricerca con [`SOUND_SEARCH`](configuration#search) |
| Manca un brano nuovo | Verrà analizzato la prossima volta che accendi il computer con l’analizzatore |
| Manca un brano privato | I brani privati vengono analizzati solo se [lo consenti](private#analyze) |

La prima ricerca dopo un periodo di inattività richiede qualche secondo perché il server deve caricare il modello.
