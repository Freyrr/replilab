# Roadmap

[English](../ROADMAP.md) · **Italiano**

Dettaglio ed exit criteria: `PROJECT_SPEC.md`, sezione 16. Tutte le verifiche
usano l'app demo del progetto, mai siti pubblici.

| Fase | Contenuto | Stato | Verifica principale |
| --- | --- | --- | --- |
| 0 | Foundation | completata | `scripts/check.py` |
| 1 | Discovery MVP | completata | `test_discovery.py` |
| 2 | Hybrid Browser Exploration | completata, senza Browser Use (ADR-009) | `test_discovery.py` |
| 3 | Functional Intelligence | completata | `test_analysis.py` |
| 4 | API Intelligence | completata | `test_analysis.py` |
| 5 | Semantic Model | completata, senza Owlready2 (ADR-012) | `test_analysis.py` |
| 6 | Workflow Intelligence | completata | `test_analysis.py` |
| 7 | Blueprint Generator | completata | `test_blueprint.py` |
| 8 | Reconstruction & Comparison | completata | `test_reconstruction.py` |
| 9 | Validazione su applicazioni reali | in corso | `validate_realworld.py`: `juice-shop`, `gitea`, `odoo`, `dolibarr`, `erpnext` |

## Limiti noti
- L'accesso è di un solo amministratore locale: non ci sono ruoli, inviti né
  gestione multiutente. Va comunque usata solo su questo computer.
- La validazione reale copre una SPA (Juice Shop), un'applicazione con pagine
  generate dal server (Gitea) e tre gestionali (Odoo, Dolibarr, ERPNext), tutti
  locali. Manca lo staging di un committente.
- Le applicazioni che leggono con `POST` mostrano i dati solo dopo che una persona
  ha dichiarato quelle letture, una per una (ADR-019). GraphQL non è coperto.
- Se c'è un accesso, metà del limite di pagine resta per dopo il login; a pari
  distanza dalla partenza si visita una sezione per volta. Di un elenco con
  ordinamenti o pagine diverse si visitano pochi esempi.
- La documentazione dell'API (Swagger UI, ReDoc, RapiDoc) viene segnalata ma non
  esplorata né letta. JSON, testi e archivi non sono pagine.
- Gli screenshot si fermano a 10.000 pixel di altezza.
- Senza API, un'entità si deduce da un elenco con un dettaglio o da due dettagli; i
  suoi campi, dalle colonne e dalle etichette delle pagine.
- Nei gestionali si leggono i modelli che l'applicazione descrive e i record dentro
  altri record, con i limiti dell'ADR-022 (`test_entities.py`).
- Gli elementi generici cliccabili, come un `div`, si riconoscono da `onclick` o
  dal cursore a mano; di quelli ripetuti si provano solo i primi due.
- Righe, comandi sul singolo record e moduli a passaggi si provano senza scrivere,
  con i limiti dell'ADR-020.
- Dei campi si registrano tipo, vincoli, valori ammessi con il loro testo, scelta
  multipla e tipi di file. Oltre 50 valori se ne conta solo il numero e si tengono
  i primi 50 codici. Non si rilevano i campi che compaiono in base a una scelta.
- I moduli senza `<form>` si riconoscono dal pulsante che li invia: `type="submit"`
  o un nome come «Accedi», «Salva», «Invia» (`test_formless.py`). Il loro metodo
  HTTP resta ignoto finché non si osserva l'invio.
- Dopo l'accesso le pagine pubbliche si rivedono una volta: se offrono comandi
  nuovi, si conservano sia la versione del visitatore sia quella di chi è entrato.
- Un pulsante presente in quasi tutte le pagine si prova una volta sola.
- Email, carte e token vengono oscurati nei testi e nei nomi dei campi, non negli
  screenshot. Gli indirizzi perdono i parametri con un'email; quelli con un'email nel percorso non
  si visitano.
- Una registrazione non viene scambiata per un accesso se chiede due password, o
  se lo dicono l'indirizzo o il campo.
- Delle tabelle si registrano colonne, ordinamenti, numero di righe e tipo di
  scheda a cui portano le celle, non i dati. Ricerca, filtri e paginazione si riconoscono dai nomi dei parametri in
  link, moduli e chiamate API (`test_lists.py`): i nomi insoliti risultano filtri.
- L'accesso in due passaggi funziona se utente e password stanno sullo stesso
  sito (`test_two_step_login.py`); i collegamenti inviati per email no.
- API e CDN su altri indirizzi vanno autorizzate come servizi collegati
  (ADR-016), e i siti di accesso SSO come tali (ADR-018). Scelta dell'account,
  conferma dei permessi e accesso in una finestra separata non sono gestiti.
- Le finestre che coprono la pagina si chiudono solo rifiutando: se un sito
  offre soltanto «Accetta», le sue interazioni non vengono eseguite.
- La ricostruzione è scritta da una persona o da un coding agent a partire dal
  Blueprint: la piattaforma pianifica e confronta, non genera codice.
- WebSocket e worker sono bloccati (ADR-014): i siti che ne dipendono
  risultano incompleti, e la run lo segnala.
- Un `GET` che modifica dati sul server non è riconoscibile dal browser.
- Una discovery vede un solo ruolo: per i permessi servono più discovery.
- Provider linguistici: solo Ollama; le loro proposte sono in italiano.
- L'interfaccia è in italiano e in inglese, con i limiti dell'ADR-021.

## Possibili prossimi passi
1. Provare lo staging autorizzato di un committente.
2. Riconoscere azioni di gruppo, esportazioni, campi che dipendono da altri ed
   elenchi che si caricano scorrendo.
3. Leggere la specifica OpenAPI pubblicata dall'applicazione, quando c'è.
4. Aggiungere ruoli e gestione utenti, prima di qualsiasi uso condiviso.
