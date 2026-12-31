# Validazione su applicazioni reali

[English](../VALIDATION_REAL_APPLICATIONS.md) · **Italiano**

Questa validazione misura Replilab fuori dalla fixture sintetica senza violare
il vincolo della specifica: **non si analizzano siti pubblici instabili né
applicazioni di terzi senza autorizzazione**. I bersagli devono essere locali,
resettabili e contenere dati sintetici.

## Livelli

1. **Fixture controllata**: `fixtures/demo-app`, usata da `scripts/check.py` e
   dalla CI. Resta il test deterministico principale.
2. **Applicazioni open-source self-hosted**: applicazioni reali avviate in
   Docker sulla rete interna del progetto. Sono il primo benchmark esterno.
3. **Staging del committente**: solo con autorizzazione esplicita, dati
   sintetici o anonimizzati e possibilità di ripristinare l'ambiente.

I risultati dei livelli 2 e 3 non sostituiscono la CI: servono a scoprire gap
di copertura, euristiche errate e problemi di scala.

## Primo bersaglio: OWASP Juice Shop

`validation/compose.juice-shop.yaml` avvia OWASP Juice Shop 17.2.0 con digest
bloccato. È una SPA reale con login, REST API, catalogo, carrello e aree che
cambiano dopo l'autenticazione. Essendo self-hosted e progettata per esercizi
locali, è lecito analizzarla e resettarla.

```bash
python scripts/validate_realworld.py --target juice-shop
```

Opzioni:

- `--strict`: fallisce se anche le soglie di qualità non sono raggiunte;
- `--keep-stack`: lascia attivo lo stack isolato per ispezioni;
- `--project-name`, `--api-port`, `--target-port`: cambiano progetto e porte,
  così anche due validazioni locali possono restare separate;
- `--api-base`: indirizzo dell'API Replilab, utile solo per configurazioni non standard.

Lo script usa il progetto Compose separato `replilab-validation`: database,
volumi, rete e segreti sono distinti dallo stack principale e l'API è esposta
per default su `127.0.0.1:18000`, quindi una validazione non interrompe backend
o worker già in uso. In assenza di `--keep-stack` i container isolati vengono
fermati alla fine; volumi e report restano disponibili per ispezione.

Lo script:

1. avvia Juice Shop in un container nuovo sulla rete `target` del progetto isolato;
2. autorizza solo l'origine esatta `http://juice-shop:3000` in quel progetto,
   senza modificare `.env` né ereditare altre eccezioni private locali;
3. registra un utente sintetico con password casuale;
4. accede all'API isolata di Replilab; se manca una password amministratore
   persistente, ne usa una temporanea mantenuta solo in memoria;
5. crea un progetto, autorizza il target ed esegue una discovery limitata;
6. risponde alla richiesta di login con le credenziali sintetiche;
7. raccoglie pagine, azioni, evidenze, finding, coverage e Blueprint;
8. produce `validation/reports/<target>-<data>.json`.

Le password generate non vengono scritte nel report né nel repository. Il report
non contiene il contenuto grezzo delle evidenze, ma identificativi, conteggi,
modelli osservati, gap e risultati delle metriche.

Le parti pure dello scorecard hanno test rapidi:

```bash
python scripts/test_validate_realworld.py
```

## Ground truth e scorecard

`validation/targets/juice-shop.json` distingue aspettative **core** ed
**extended**. Il nucleo deve funzionare per considerare la prova significativa;
la parte estesa misura quanto la piattaforma copre un'applicazione reale senza
trasformare ogni lacuna nota in un fallimento infrastrutturale.

Metriche attuali:

- recall dei modelli di pagina attesi;
- recall degli endpoint API attesi;
- recall delle entità attese;
- copertura delle evidenze nei finding osservati o dedotti; le ipotesi dichiarate,
  come un permesso mai visto con un ruolo, sono contate a parte;
- stato finale della discovery e gap dichiarati;
- validità del Blueprint;
- assenza della password, dell'email sintetica e dei segreti di sessione nei
  dati esposti dall'API.

La precisione non è calcolata in questa prima versione: l'inventario è
intenzionalmente parziale e pagine o endpoint extra non sono necessariamente
errori. L'elenco degli extra resta nel report e va classificato a mano quando si
costruisce una ground truth più completa.

## Esito e uso corretto

L'uscita è zero se la validazione è operativamente riuscita: discovery conclusa,
pagine ed evidenze acquisite, Blueprint valido e segreti assenti. I richiami di
qualità sotto soglia sono sempre mostrati, ma fanno fallire il comando solo con
`--strict`. Questa distinzione evita di scambiare un gap reale del prodotto per
un'infrastruttura rotta; quando le soglie saranno stabili, `--strict` potrà
diventare un job periodico.

Un risultato con recall bassa non è automaticamente un fallimento da nascondere:
va trasformato in limiti documentati o in task di miglioramento. In particolare
vanno separati:

- limiti del crawler o delle interazioni;
- euristiche errate di analisi funzionale, API o semantica;
- comportamenti del target non osservabili black-box;
- lacune della ground truth.

## Primo risultato misurato

Il primo run su Juice Shop è terminato come `completed_with_gaps`, quindi la
validazione è operativamente riuscita ma non ancora completa qualitativamente:

- 8 pagine, 17 azioni, 153 evidenze, 76 finding, 13 endpoint e 6 entità;
- recall core: pagine 1.0 e API 1.0;
- recall extended: pagine 0.5, API 0.667, entità 0.25;
- copertura delle evidenze 1.0, Blueprint valido, scan dei segreti passato.

Le attese estese iniziali includevano anche `POST /api/Users/`; quella chiamata
è stata poi spostata in `deferred_expectations`, perché la registrazione usata
dallo script è provisioning esterno e la validazione resta non distruttiva. A
parità di osservazioni il recall API extended corretto è quindi 0.8.

I gap principali emersi sono: login reattivo/a più passaggi non ancora coperto
in modo affidabile, contenuti WebSocket non osservati per scelta di sicurezza,
dipendenza esterna `cdnjs.cloudflare.com` non autorizzata, limite di 10
interazioni raggiunto, una pagina non acquisita e 7 possibili azioni non
eseguite. Inoltre l'endpoint `/rest/products/search` veniva classificato come
entità `Search` invece che come catalogo `Product`: questa euristica è stata
corretta considerando `search`, `find`, `query` e `filter` come operazioni sulla
risorsa indicata dal segmento precedente del percorso.

Il run ha anche esposto e fatto correggere due problemi reali della piattaforma:
un `TypeError` nell'analisi dei workflow causato da valori JSON annidati e
l'importazione accidentale di Playwright nell'immagine API. Tutti questi casi
sono ora coperti da regression test.

## Secondo risultato misurato

Con login, finestre e moduli senza `<form>` supportati, il run del 28 dicembre 2026
ha dato:

- 12 pagine, 26 azioni, 335 evidenze, 173 finding (43 ipotesi), 17 endpoint, 7 entità;
- recall core 1.0; recall extended: pagine 0.667, API 1.0, entità 0.5;
- 7 pulsanti premuti con successo, contro nessuno nel primo run;
- ogni finding osservato o dedotto ha un'evidenza; Blueprint valido, scan dei
  segreti passato.

Il login non partiva per due motivi: la pagina non usa `<form>`, e Socket.IO,
bloccato a metà, occupava tutte le connessioni del browser (ADR-014).

## Terzo risultato misurato

Lo stesso giorno, rivedendo le pagine pubbliche dopo l'accesso:

- 13 modelli di pagina (19 versioni, tra visitatore e cliente), 17 endpoint, 9 entità,
  498 evidenze, 171 finding (20 ipotesi);
- recall core 1.0; recall extended: pagine 0.833, API 1.0, entità 1.0;
- 9 pulsanti premuti su 10; il decimo, «Add to Basket», è bloccato perché scrive;
- nessuna soglia mancata, Blueprint valido, scan dei segreti passato.

Il run ha fatto correggere tre difetti generali: i comandi visibili solo dopo
l'accesso non venivano provati; l'email dell'utente restava nei titoli e nelle
etichette; gli oggetti incartati (`{"data": {...}}`) non diventavano entità.

Restano aperti:

- `/#/score-board` non è collegata da nessuna pagina: è nascosta di proposito;
- gli screenshot non vengono oscurati e possono mostrare l'email dell'account;
- i moduli che scrivono non sono stati provati, perché richiedono un'approvazione.

## Secondo bersaglio: Gitea

`validation/compose.gitea.yaml` avvia Gitea 28.5.0 (variante senza root, digest
bloccato): un'applicazione con pagine generate dal server, elenchi, ricerca,
paginazione e moduli. I dati stanno in memoria e ogni avvio riparte da zero;
aggiornamenti e risorse esterne sono disattivati.

```bash
python scripts/validate_realworld.py --target gitea
```

La preparazione è descritta in `validation/targets/gitea.json`: un comando crea un
utente non amministratore, poi la sua API crea due archivi e sette segnalazioni. La
password passa solo per l'ambiente del processo, mai nel comando.

Risultato del 28 dicembre 2026, con le attese scritte prima del primo run:

- 37 modelli di pagina (49 versioni), 214 evidenze, 549 finding (124 ipotesi);
- recall core 1.0; recall extended: pagine 0.7, entità 0.5 (`Issue`);
- nessuna soglia mancata, Blueprint valido, scan dei segreti passato.

Nel primo run la documentazione Swagger consumava quasi tutto il limite di pagine; nel
secondo il recall delle pagine era 0.4 e lo scan dei segreti falliva. I run hanno
fatto correggere:

- limite di pagine speso in documentazione, documenti, varianti dello stesso elenco
  e pagine da visitatore, prima dell'accesso;
- email lasciate negli indirizzi (`mailto:` e parametri di ricerca);
- nessuna entità dedotta quando l'applicazione non usa API;
- **worker fermo per sempre**: il segnale di vita aspettava una modifica non ancora
  confermata dallo stesso processo (`test_run_locks.py`);
- **una scrittura per visita non bloccata**, inviata alla chiusura della pagina
  (ADR-014).

Juice Shop, ripetuto dopo queste correzioni, dà gli stessi recall del terzo run.

Restano aperti: le pagine `issues`, `labels` e `milestones` dell'archivio, oltre il
limite di 40 pagine; l'entità `Repository`, che non ha un identificativo riconoscibile
negli indirizzi; i moduli che scrivono, mai inviati.

## Terzo bersaglio: Odoo

`validation/compose.odoo.yaml` avvia Odoo Community 19.0 (digest bloccato) con
contatti, CRM, vendite e i dati dimostrativi: un gestionale con molti moduli,
costruito dal browser. Il suo database sta in memoria e solo Odoo lo raggiunge.
L'immagine occupa circa 3,3 GB e il primo avvio richiede alcuni minuti.

```bash
python scripts/validate_realworld.py --target odoo
```

Odoo legge quasi tutto con richieste `POST`. Il bersaglio elenca quelle ammesse
come letture (ADR-019); lo script le approva quando compaiono e ripete la
discovery, al massimo cinque volte. `/web/action/run` e la messaggistica restano
bloccate, perché possono scrivere.

Risultato del 29 dicembre 2026:

| | senza approvazioni | con 6 letture approvate |
| --- | --- | --- |
| pagine attese | 0 su 8 | 4 su 8 |
| API attese | 0 | 2 su 3 |
| entità attese | 0 su 4 | 1 su 4 (`ResPartner`) |

La prima colonna viene dal primo run, fallito subito dopo l'accesso; anche con
l'accesso riuscito, senza approvazioni le pagine mostravano solo la cornice.
Soglie raggiunte (0.5 per le pagine), Blueprint valido, scan dei segreti passato.
Le attese sulle pagine sono quelle scritte prima del primo run. I nomi di API ed
entità sono stati corretti dopo, perché non erano quelli usati da Odoo.

I run hanno fatto correggere:

- run fallita quando la pagina dopo l'accesso era lenta, pur avendo il server
  già risposto (`test_slow_submit.py`);
- letture tramite `POST` impossibili da ammettere (ADR-019);
- **scritture della pagina d'arrivo ammesse insieme all'accesso**: Odoo segnava
  dei messaggi come letti (ADR-014);
- entità dedotte dalle risposte JSON-RPC.

Lo stesso giorno, imparando ad aprire le righe degli elenchi (ADR-020), le pagine
attese trovate salgono a 5 su 8: si raggiunge la scheda di un contatto,
`/odoo/contacts/{id}`. API ed entità non cambiano. Il run ha fatto correggere:

- righe riconosciute ma mai aperte, perché il menu consumava tutte le interazioni;
- pagina letta prima che il clic facesse partire la navigazione (`test_records.py`).

Gitea e Juice Shop, ripetuti, danno gli stessi recall di prima.

Il 30 dicembre 2026, leggendo i modelli descritti da Odoo e i record annidati
(ADR-022), i risultati diventano:

| | 29 dicembre | 30 dicembre |
| --- | --- | --- |
| pagine attese | 5 su 8 | 6 su 8 |
| API attese | 2 su 3 | 2 su 3 |
| entità attese | 1 su 4 | 3 su 4 |
| entità trovate | 3 | 24 |
| riferimenti tra entità | non contati | 59, di cui 58 dichiarati da Odoo |

Due condizioni della prova sono cambiate: all'utente sono assegnati cinque ordini
dimostrativi, perché la vista iniziale mostra solo i propri, e i giri di
approvazione passano da 4 a 6. La scheda dell'ordine si raggiunge per questo. Il
run finale contava 26 entità: due erano doppioni ricavati dall'indirizzo delle
schede. Corretto il difetto, i numeri della tabella vengono dalla nuova analisi
degli stessi dati.

Gitea e Juice Shop, ripetuti, non perdono nulla di ciò che trovavano prima.

Resta aperto il CRM, che dipende da `/web/action/run`: può scrivere, quindi non
viene approvata.

## Quarto bersaglio: Dolibarr

`validation/compose.dolibarr.yaml` avvia Dolibarr 22.0.5 (digest bloccato) con
clienti, prodotti, preventivi, ordini e fatture: un gestionale con pagine generate
dal server, dove `card.php?id=3` apre un record. I dati sono sintetici, creati da
`validation/seeds/dolibarr.php`; il database sta in memoria.

```bash
python scripts/validate_realworld.py --target dolibarr
```

Risultati del 31 dicembre 2026, con lo stesso limite di 60 pagine:

| | codice precedente | codice attuale |
| --- | --- | --- |
| pagine attese | 5 su 10 | 10 su 10 |
| entità attese | 0 su 5 | 5 su 5 |
| link che modificano dati, non aperti | 4 | 82 |

Blueprint valido, scan dei segreti passato. I run hanno fatto correggere:

- schede distinte da un parametro, prima confuse in una pagina sola;
- link con un token anti-falsificazione, prima seguiti;
- filtri dell'elenco scambiati per campi del record;
- linguette di una scheda scambiate per entità.

Resta aperto un doppione: il cliente è `Societe` ma anche `Comm`, perché ha due
schede in due cartelle.

## Quinto bersaglio: ERPNext

`validation/compose.erpnext.yaml` avvia ERPNext 15.129.5 (digest bloccato) con i
suoi dati dimostrativi: un gestionale costruito dal browser, dove ogni documento
dichiara il proprio tipo e ha per indirizzo un codice o un nome. Il primo avvio
richiede circa 7 minuti e l'immagine occupa circa 4 GB. Il database si perde quando
i container si fermano.

```bash
python scripts/validate_realworld.py --target erpnext
```

Risultati del 31 dicembre 2026:

| | prima misura | ultima misura |
| --- | --- | --- |
| pagine visitate | 40 | 50 |
| API attese | 0 su 1 | 1 su 1 |
| entità attese | 2 su 5 | 4 su 5 |
| pagine attese | elenco diverso | 6 su 7 |
| scan dei segreti | **fallito** | passato |

**Il confronto non è alla pari.** Tra le due misure sono cambiate anche le
condizioni: si parte dall'elenco degli ordini e non dalla pagina iniziale, il
limite passa da 40 a 50 pagine, le letture approvate sono di più e l'elenco delle
pagine attese è stato riscritto. Il miglioramento non viene quindi solo dal codice.

I run hanno fatto correggere:

- **un'email salvata in chiaro**: ERPNext usa l'indirizzo dell'utente come nome di
  un campo, e si oscuravano solo i valori. Ora si oscurano anche i nomi. Le analisi
  già salvate non vengono ripulite;
- pagine lette quando c'era solo la cornice: ora si aspetta anche che il numero di
  elementi smetta di cambiare, per 10 secondi al massimo;
- script, fogli di stile e immagini contati come API;
- record senza `id`, elenchi con colonne separate dai valori e schede con un codice
  o un nome nell'indirizzo (ADR-022).

Restano fuori le fatture (`/app/sales-invoice` e `SalesInvoice`). Il limite di 50
pagine ne ha lasciate 185 da visitare: è la causa probabile, non verificata. `user_settings.save` e
`create_dashboard_settings` non sono approvate, perché scrivono.

## Controllo di regressione

Con lo stesso codice, il 31 dicembre 2026 sono stati ripetuti gli altri bersagli.
I recall sono quelli di prima:

| | pagine attese (estese) | API | entità |
| --- | --- | --- | --- |
| Juice Shop | 0,833 | 1,0 | 1,0 |
| Gitea | 0,7 | non previste | 0,5 |
| Odoo | 0,75 | 0,667 | 0,75 |

## Regole di sicurezza per nuovi bersagli

- immagine e versione bloccate, mai `latest`;
- avvio locale o in ambiente controllato, dati sintetici;
- nessun sito pubblico come dipendenza del test;
- origine esatta autorizzata, scritture disattivate salvo approvazione umana;
- database del bersaglio resettabile;
- credenziali generate a runtime, mai committate;
- report senza contenuto grezzo di evidenze o segreti;
- risultato archiviato con versione del bersaglio e limiti della run.
