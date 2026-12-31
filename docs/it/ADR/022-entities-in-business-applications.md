# ADR-022: entità e riferimenti nei gestionali

[English](../../ADR/022-entities-in-business-applications.md) · **Italiano**

**Stato:** accettato (2026-12-30), esteso a Dolibarr ed ERPNext (2026-12-31)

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

**Quale record mostra una pagina o una risposta:**

- **Parametro nell'indirizzo:** `/orders/card.php?id=3` è la scheda di un ordine,
  come `/orders/3`. Contano `id`, `uuid`, `pk`, `rowid` e `record`; nomi come
  `socid` solo se lo script si chiama `card`, `view`, `detail` o simili, perché in
  un elenco sono filtri. Il nome dell'entità viene dalla cartella.
- **Linguette:** in una cartella che ha una scheda, `/orders/note.php?id=3` parla
  dello stesso ordine. I campi di ricerca di un elenco non sono campi del record.
- **Codici e nomi nel percorso:** `SAL-ORD-2026-00005`, `SKU004` e i nomi con
  spazi, come `/customer/Ditta%20Rossi`, valgono come un numero.
- **Record che dichiarano il proprio tipo:** con `doctype` o `__typename` il tipo è
  quello, e `name` li identifica se manca `id`. Senza tipo, `name` non basta.
- **Colonne separate dai valori:** `{"keys": [...], "values": [[...]]}` torna un
  elenco di record; il modello è quello chiesto dalla richiesta.

Un link che porta con sé un token anti-falsificazione (`token`, `_csrf`,
`_wpnonce`…) dichiara di modificare dati: non si apre.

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

**Limiti:** le descrizioni GraphQL, OData e OpenAPI non si leggono. Un
identificativo con un altro nome non si riconosce, salvo `name` nei record che
dichiarano il proprio tipo. Se il record ha come indirizzo una parola
sola, come `/customer/Azzurra`, ogni scheda resta una pagina a sé. Due schede dello stesso
record in cartelle diverse danno due entità: in Dolibarr `Comm` è `Societe`.

**Verifica:** `test_entities.py`, `test_business_pages.py`, `test_data_helpers.py`,
`test_network_recorder.py`.
