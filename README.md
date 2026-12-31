# Replilab

**English** · [Italiano](README.it.md)

A platform that analyses **authorised** web applications and produces a verifiable
Reconstruction Blueprint. The specification calls it "WRE Platform".

Status: phases 0-8 done; validated on five real applications running locally. Known
limits are in the [roadmap](docs/ROADMAP.md). See also the
[specification](docs/PROJECT_SPEC.md), the [decisions](docs/ADR/) and the
[real-world validation](docs/VALIDATION_REAL_APPLICATIONS.md).

[Project website](https://freyrr.github.io/replilab/) ·
[Download the latest version](https://github.com/Freyrr/replilab/releases/latest)

## Getting started

All you need is Docker with Compose. Before signing in for the first time, copy
`.env.example` to `.env` and set `REPLILAB_ADMIN_PASSWORD` to at least 12 characters:
without a password the dashboard stays locked and the login reports that
authentication is not configured.

```
docker compose up --build --wait
```

There is a single local administrator, `admin` by default. A session lasts 12 hours.
To change the password, edit `.env` and run `docker compose up -d --wait backend`
(`restart` does not read the file again): open sessions are closed. After 5 failed
attempts, sign-in is blocked for up to 60 seconds.

| Service | Address |
| --- | --- |
| Dashboard | http://localhost:5173 |
| API documentation | http://localhost:8000/docs |
| Demo app for testing | http://localhost:8100 |

All ports are open on this computer only. `docker compose down` stops the stack and
keeps the data. The values you can change are in `.env.example`.

## Usage

1. **Project**: create a project and add a target. You must declare that you are
   authorised to analyse it.
2. **Discovery**: start the exploration. If it finds a login it stops and asks for the
   credentials, which are used once and then deleted. CAPTCHAs are not bypassed.
3. **Actions**: anything that writes data stays on hold. Running it takes the project
   option and your approval, every time.
4. **Model** and **Diagrams**: check, correct or reject the results. Each one points to
   its evidence and says whether it is observed, inferred or hypothetical.
5. **Blueprint**: generate and download the ZIP for whoever does the reconstruction.
6. **Comparison**: add the reconstruction as a target, analyse it with the same role
   and compare it with the original.

From the project page you can make collected data expire after a number of days
(ADR-017): by default it stays until you delete the project.

Sites on private networks, including the demo app, are blocked. To try the demo and
its reconstruction, add this to `.env`:

```
REPLILAB_PRIVATE_ORIGINS=http://demo:8000,http://rebuild:8000
```

then start with `docker compose --profile rebuild up --build --wait` and use
`http://demo:8000` as the target and `http://rebuild:8000` as the reconstruction.

### Language

The interface is in English and Italian: switch with the button at the top right.
Blueprints and exports also come out in the chosen language (ADR-021).

### Language model (optional)

With `REPLILAB_LLM_MODEL`, an Ollama model suggests names and descriptions, which you
accept by hand. It is slow without a GPU: the analysis waits for it for 2 minutes at
most. The model receives observed names and paths, never credentials.

## Checks

```
python scripts/check.py
```

It builds the images, starts the stack and runs lint, type checks, tests and smoke
tests in parallel. CI uses the same command. The first run downloads Chromium.

For a controlled test on a real self-hosted application:

```
python scripts/validate_realworld.py --target juice-shop
python scripts/validate_realworld.py --target gitea
python scripts/validate_realworld.py --target odoo
python scripts/validate_realworld.py --target dolibarr
python scripts/validate_realworld.py --target erpnext
```

It uses an isolated Compose project, not public sites and not the main stack. Method
and limits are in the [real-world validation](docs/VALIDATION_REAL_APPLICATIONS.md).

## Local Python environment

Optional, useful for the editor and the unit tests:

```
cd backend
uv sync
uv run pytest -m "not integration and not browser"
```

Libraries and caches stay inside the project, in `backend/.venv` and
`backend/.uv-cache`. Chromium is only in the Docker image.

## Structure

- `backend/`: FastAPI API, discovery worker, analysis, exports and Crawl4AI adapter
- `frontend/`: React dashboard (working on it outside Docker requires Node 24)
- `fixtures/demo-app/`: controlled target for the tests, with synthetic data; the test
  accounts are in `demo_app/store.py`
- `fixtures/demo-rebuild/`: the demo rewritten from the Blueprint alone, to try the comparison
- `validation/`: self-hosted targets, expectations and reports for the tests on real applications
- `docs/`: documentation in English, with the Italian version in `docs/it/`
- `site/`: project website in English, with the Italian version in `site/it/`, published by `.github/workflows/pages.yml`
- `scripts/check.py`: full checks
- `scripts/validate_realworld.py`: manual validation against real local targets

## Contributing and license

How to report problems and propose changes is explained in
[CONTRIBUTING.md](CONTRIBUTING.md). The project is released under the
[Apache 2.0](LICENSE) license.
