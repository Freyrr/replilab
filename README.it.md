# Replilab

[English](README.md) · **Italiano**

Piattaforma per analizzare applicazioni web **autorizzate** e produrre un
Reconstruction Blueprint verificabile. Nella specifica si chiama "WRE Platform".

Stato: fasi 0-8 realizzate; validate cinque applicazioni reali locali. Limiti noti nella
[roadmap](docs/it/ROADMAP.md). Vedi anche [specifica](docs/it/PROJECT_SPEC.md),
[decisioni](docs/it/ADR/) e [validazione reale](docs/it/VALIDATION_REAL_APPLICATIONS.md).

[Sito del progetto](https://freyrr.github.io/replilab/) ·
[Scarica l'ultima versione](https://github.com/Freyrr/replilab/releases/latest)

## Avvio

Serve solo Docker con Compose. Prima del primo accesso copia `.env.example` in `.env`
e imposta `REPLILAB_ADMIN_PASSWORD` con almeno 12 caratteri: senza password la
dashboard resta bloccata e il login risponde che l'autenticazione non è configurata.

```
docker compose up --build --wait
```

L'accesso usa un solo amministratore locale, di default `admin`. La sessione dura
12 ore. Per cambiare la password modifica `.env` ed esegui
`docker compose up -d --wait backend` (`restart` non rilegge il file): le sessioni
aperte si chiudono. Dopo 5 tentativi falliti l'accesso si blocca per
un massimo di 60 secondi.

| Servizio | Indirizzo |
| --- | --- |
| Dashboard | http://localhost:5173 |
| Documentazione API | http://localhost:8000/docs |
| App demo di test | http://localhost:8100 |

Tutte le porte sono aperte solo su questo computer. `docker compose down` ferma
lo stack e conserva i dati. I valori modificabili sono in `.env.example`.

## Uso

1. **Progetto**: crea un progetto e aggiungi un target. Devi dichiarare di
   essere autorizzato ad analizzarlo.
2. **Discovery**: avvia l'esplorazione. Se trova un login si ferma e ti chiede
   i dati, usati una volta e poi cancellati. Le CAPTCHA non vengono aggirate.
3. **Azioni**: ciò che scrive dati resta fermo. Per eseguirlo servono l'opzione
   del progetto e la tua approvazione, ogni volta.
4. **Modello** e **Diagrammi**: controlla, correggi o rifiuta i risultati.
   Ognuno rimanda alle evidenze e indica se è osservato, dedotto o ipotetico.
5. **Blueprint**: genera e scarica lo ZIP da dare a chi ricostruisce.
6. **Confronto**: aggiungi la ricostruzione come target, analizzala con lo
   stesso ruolo e confrontala con l'originale.

Dalla pagina del progetto si può far scadere i dati raccolti dopo un numero di giorni
(ADR-017): di default restano finché non elimini il progetto.

I siti su rete privata, compresa l'app demo, sono bloccati. Per provare con la
demo e la sua ricostruzione scrivi in `.env`:

```
REPLILAB_PRIVATE_ORIGINS=http://demo:8000,http://rebuild:8000
```

poi avvia con `docker compose --profile rebuild up --build --wait` e usa
`http://demo:8000` come target e `http://rebuild:8000` come ricostruzione.

### Lingua

L'interfaccia è in italiano e in inglese: si cambia con il pulsante in alto a destra.
Anche Blueprint ed esportazioni escono nella lingua scelta (ADR-021).

### Modello linguistico (facoltativo)

Con `REPLILAB_LLM_MODEL` un modello Ollama propone nomi e descrizioni, da
accettare a mano. Senza GPU è lento: l'analisi lo aspetta al massimo 2 minuti.
Il modello riceve nomi e percorsi osservati, mai credenziali.

## Verifica

```
python scripts/check.py
```

Costruisce le immagini, avvia lo stack ed esegue in parallelo lint, tipi, test
e smoke test. È lo stesso comando usato dalla CI. La prima volta scarica
Chromium.

Per una prova controllata su un'applicazione reale self-hosted:

```
python scripts/validate_realworld.py --target juice-shop
python scripts/validate_realworld.py --target gitea
python scripts/validate_realworld.py --target odoo
python scripts/validate_realworld.py --target dolibarr
python scripts/validate_realworld.py --target erpnext
```

Usa un progetto Compose isolato, non siti pubblici e non lo stack principale.
Metodo e limiti sono in [validazione reale](docs/it/VALIDATION_REAL_APPLICATIONS.md).

## Ambiente Python locale

Facoltativo, utile per l'editor e i test unitari:

```
cd backend
uv sync
uv run pytest -m "not integration and not browser"
```

Librerie e cache restano nel progetto, in `backend/.venv` e `backend/.uv-cache`.
Chromium si trova solo nell'immagine Docker.

## Struttura

- `backend/`: API FastAPI, worker delle discovery, analisi, esportazioni e adapter Crawl4AI
- `frontend/`: dashboard React (per lavorarci fuori da Docker serve Node 24)
- `fixtures/demo-app/`: bersaglio controllato per i test, con dati sintetici;
  gli account di prova sono in `demo_app/store.py`
- `fixtures/demo-rebuild/`: la demo riscritta dal solo Blueprint, per provare il confronto
- `validation/`: bersagli self-hosted, aspettative e report delle prove su applicazioni reali
- `docs/`: documentazione in inglese, con la versione italiana in `docs/it/`
- `site/`: sito del progetto in inglese, con la versione italiana in `site/it/`, pubblicato da `.github/workflows/pages.yml`
- `scripts/check.py`: controlli completi
- `scripts/validate_realworld.py`: validazione manuale contro bersagli reali locali

## Partecipare e licenza

Le norme per segnalare problemi e proporre modifiche sono in
[CONTRIBUTING.it.md](CONTRIBUTING.it.md). Il progetto è distribuito con licenza
[Apache 2.0](LICENSE).
