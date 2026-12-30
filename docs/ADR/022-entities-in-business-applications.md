# ADR-022: entità e riferimenti nei gestionali

**Stato:** accettato (2026-12-30)

**Contesto:** un gestionale mostra molte informazioni insieme: un ordine contiene
il cliente, le righe, i prodotti, le etichette. Replilab ricavava un'entità sola
per risposta e riconosceva un riferimento solo da nomi come `customer_id`. In
Odoo trovava una delle quattro entità attese, benché l'applicazione inviasse da
sé la descrizione completa dei propri modelli.

**Decisione:** le fonti sono quattro, tutte già presenti in ciò che si osserva.
Non si esegue nessuna richiesta in più.

- **Modelli descritti dall'applicazione:** se una risposta elenca dei campi con
  nome e tipo, si conservano nome, etichetta, tipo, obbligatorietà, valori
  ammessi e modello a cui rimandano. Si riconoscono due forme, la mappa di campi
  e l'elenco di campi, senza regole per un prodotto specifico. Si leggono dal
  corpo intero, perché i campioni oscurati ne tengono solo una parte.
- **Record dentro altri record:** oggetti con un identificativo, elenchi di
  oggetti e coppie `[7, "Azzurra"]` sono riferimenti, fino a quattro livelli. Il
  nome dell'entità viene dalla dichiarazione, se c'è; altrimenti da un'entità con
  gli stessi campi, se è una sola; altrimenti dal nome del campo.
- **Più elenchi nella stessa risposta:** ognuno è un'entità.
- **Pagine generate dal server:** le colonne di una tabella e le etichette di una
  scheda sono campi; se le celle portano a un'altra scheda, sono riferimenti. Si
  conservano etichette e forma del collegamento, mai i valori.

Se una scheda ha caricato proprio il record indicato dal suo indirizzo, l'entità è
quella dell'API: `/sales/7` non ne aggiunge una seconda di nome diverso.

**Che cosa è osservato e che cosa no:** un campo è osservato solo se compare in un
record. Campi, stati e legami soltanto dichiarati restano dedotti, e la relazione
dice se viene da una dichiarazione. Un modello mai visto e soltanto nominato non
diventa un'entità: il campo ne riporta il nome in `references`.

**Conseguenze:** gli stati dichiarati compaiono nel ciclo di vita anche se nessun
record li ha. Il diagramma mostra al massimo 30 campi per entità, tralasciando
quelli solo dichiarati; il modello e lo schema proposto li hanno tutti. Le
analisi già fatte non cambiano finché non si ripete la discovery.

**Limiti:** le descrizioni GraphQL, OData e OpenAPI non si leggono. I record il
cui identificativo non si chiama `id`, `_id` o `uuid` non si riconoscono. Le
schede distinte solo da un parametro, come `card.php?id=3`, non sono dettagli.

**Verifica:** `test_entities.py`, `test_business_pages.py`.
