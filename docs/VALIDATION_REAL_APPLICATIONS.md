# Validation on real applications

**English** · [Italiano](it/VALIDATION_REAL_APPLICATIONS.md)

This validation measures Replilab outside the synthetic fixture without breaking the
specification's constraint: **no unstable public sites and no third-party applications
are analysed without authorisation**. Targets must be local, resettable and contain
synthetic data.

## Levels

1. **Controlled fixture**: `fixtures/demo-app`, used by `scripts/check.py` and CI. It
   remains the main deterministic test.
2. **Self-hosted open-source applications**: real applications started in Docker on the
   project's internal network. They are the first external benchmark.
3. **A client's staging environment**: only with explicit authorisation, synthetic or
   anonymised data and the ability to restore the environment.

Results from levels 2 and 3 do not replace CI: they serve to discover coverage gaps,
wrong heuristics and scale problems.

## First target: OWASP Juice Shop

`validation/compose.juice-shop.yaml` starts OWASP Juice Shop 17.2.0 with a pinned digest.
It is a real SPA with login, REST API, catalogue, basket and areas that change after
authentication. Being self-hosted and designed for local exercises, it may legitimately
be analysed and reset.

```bash
python scripts/validate_realworld.py --target juice-shop
```

Options:

- `--strict`: also fails if the quality thresholds are not reached;
- `--keep-stack`: leaves the isolated stack running for inspection;
- `--project-name`, `--api-port`, `--target-port`: change project and ports, so two local
  validations can also stay separate;
- `--api-base`: address of the Replilab API, useful only for non-standard configurations.

The script uses the separate Compose project `replilab-validation`: database, volumes,
network and secrets are distinct from the main stack and the API is exposed by default on
`127.0.0.1:18000`, so a validation does not interrupt a backend or worker already in use.
Without `--keep-stack` the isolated containers are stopped at the end; volumes and reports
stay available for inspection.

The script:

1. starts Juice Shop in a new container on the `target` network of the isolated project;
2. authorises only the exact origin `http://juice-shop:3000` in that project, without
   changing `.env` or inheriting other local private exceptions;
3. registers a synthetic user with a random password;
4. signs in to the isolated Replilab API; if there is no persistent administrator
   password, it uses a temporary one kept only in memory;
5. creates a project, authorises the target and runs a limited discovery;
6. answers the login request with the synthetic credentials;
7. collects pages, actions, evidence, findings, coverage and Blueprint;
8. produces `validation/reports/<target>-<date>.json`.

Generated passwords are written neither to the report nor to the repository. The report
does not contain the raw content of the evidence, but identifiers, counts, observed
templates, gaps and metric results.

The pure parts of the scorecard have quick tests:

```bash
python scripts/test_validate_realworld.py
```

## Ground truth and scorecard

`validation/targets/juice-shop.json` separates **core** and **extended** expectations. The
core must work for the test to be considered meaningful; the extended part measures how
much of a real application the platform covers, without turning every known gap into an
infrastructure failure.

Current metrics:

- recall of the expected page templates;
- recall of the expected API endpoints;
- recall of the expected entities;
- evidence coverage in observed or inferred findings; declared hypotheses, such as a
  permission never seen with a role, are counted separately;
- final state of the discovery and declared gaps;
- validity of the Blueprint;
- absence of the password, the synthetic email and session secrets from the data exposed
  by the API.

Precision is not computed in this first version: the inventory is deliberately partial,
and extra pages or endpoints are not necessarily errors. The list of extras stays in the
report and must be classified by hand when a more complete ground truth is built.

## Outcome and correct use

The exit code is zero if the validation succeeded operationally: discovery completed,
pages and evidence acquired, valid Blueprint and no secrets. Quality results below the
threshold are always shown, but make the command fail only with `--strict`. This
distinction avoids mistaking a real gap in the product for broken infrastructure; when the
thresholds are stable, `--strict` can become a periodic job.

A result with low recall is not automatically a failure to hide: it must be turned into
documented limits or improvement tasks. In particular, these must be kept apart:

- limits of the crawler or of the interactions;
- wrong heuristics in the functional, API or semantic analysis;
- behaviour of the target that cannot be observed as a black box;
- gaps in the ground truth.

## First measured result

The first run on Juice Shop ended as `completed_with_gaps`, so the validation succeeded
operationally but was not yet complete in quality:

- 8 pages, 17 actions, 153 pieces of evidence, 76 findings, 13 endpoints and 6 entities;
- core recall: pages 1.0 and APIs 1.0;
- extended recall: pages 0.5, APIs 0.667, entities 0.25;
- evidence coverage 1.0, valid Blueprint, secret scan passed.

The initial extended expectations also included `POST /api/Users/`; that call was later
moved to `deferred_expectations`, because the registration used by the script is external
provisioning and the validation stays non-destructive. With the same observations, the
corrected extended API recall is therefore 0.8.

The main gaps that emerged were: reactive or multi-step login not yet reliably covered,
WebSocket content not observed by security choice, the unauthorised external dependency
`cdnjs.cloudflare.com`, the limit of 10 interactions reached, one page not acquired and 7
possible actions not run. In addition, the endpoint `/rest/products/search` was classified
as a `Search` entity instead of as the `Product` catalogue: this heuristic was corrected by
treating `search`, `find`, `query` and `filter` as operations on the resource named by the
previous path segment.

The run also exposed two real problems in the platform, since fixed: a `TypeError` in the
workflow analysis caused by nested JSON values, and the accidental import of Playwright in
the API image. All these cases are now covered by regression tests.

## Second measured result

With login, windows and forms without `<form>` supported, the run of 28 December 2026 gave:

- 12 pages, 26 actions, 335 pieces of evidence, 173 findings (43 hypotheses), 17
  endpoints, 7 entities;
- core recall 1.0; extended recall: pages 0.667, APIs 1.0, entities 0.5;
- 7 buttons pressed successfully, against none in the first run;
- every observed or inferred finding has evidence; valid Blueprint, secret scan passed.

The login did not start for two reasons: the page does not use `<form>`, and Socket.IO,
only half blocked, took up all the browser's connections (ADR-014).

## Third measured result

The same day, visiting the public pages again after login:

- 13 page templates (19 versions, between visitor and customer), 17 endpoints, 9 entities,
  498 pieces of evidence, 171 findings (20 hypotheses);
- core recall 1.0; extended recall: pages 0.833, APIs 1.0, entities 1.0;
- 9 buttons pressed out of 10; the tenth, "Add to Basket", is blocked because it writes;
- no threshold missed, valid Blueprint, secret scan passed.

The run led to fixing three general defects: commands visible only after login were not
tried; the user's email was left in titles and labels; wrapped objects
(`{"data": {...}}`) did not become entities.

Still open:

- `/#/score-board` is not linked from any page: it is hidden on purpose;
- screenshots are not redacted and may show the account's email;
- forms that write were not tried, because they require an approval.

## Second target: Gitea

`validation/compose.gitea.yaml` starts Gitea 28.5.0 (rootless variant, pinned digest): an
application with server-rendered pages, lists, search, pagination and forms. Its data is in
memory and every start begins from scratch; updates and external resources are disabled.

```bash
python scripts/validate_realworld.py --target gitea
```

The setup is described in `validation/targets/gitea.json`: a command creates a
non-administrator user, then Gitea's API creates two repositories and seven issues. The
password passes only through the process environment, never in the command.

Result of 28 December 2026, with expectations written before the first run:

- 37 page templates (49 versions), 214 pieces of evidence, 549 findings (124 hypotheses);
- core recall 1.0; extended recall: pages 0.7, entities 0.5 (`Issue`);
- no threshold missed, valid Blueprint, secret scan passed.

In the first run the Swagger documentation used up almost the whole page limit; in the
second the page recall was 0.4 and the secret scan failed. The runs led to fixing:

- page limit spent on documentation, documents, variants of the same list and visitor
  pages, before login;
- emails left in addresses (`mailto:` and search parameters);
- no entity inferred when the application does not use APIs;
- **worker stopped forever**: the heartbeat was waiting for a change not yet committed by
  the same process (`test_run_locks.py`);
- **one unblocked write per visit**, sent when the page closed (ADR-014).

Juice Shop, repeated after these fixes, gives the same recalls as the third run.

Still open: the repository's `issues`, `labels` and `milestones` pages, beyond the limit of
40 pages; the `Repository` entity, which has no recognisable identifier in its addresses;
forms that write, never submitted.

## Third target: Odoo

`validation/compose.odoo.yaml` starts Odoo Community 19.0 (pinned digest) with contacts,
CRM, sales and the demo data: a business application with many modules, built by the
browser. Its database is in memory and only Odoo can reach it. The image takes about 3.3 GB
and the first start requires a few minutes.

```bash
python scripts/validate_realworld.py --target odoo
```

Odoo reads almost everything with `POST` requests. The target lists those allowed as reads
(ADR-019); the script approves them when they appear and repeats the discovery, five times
at most. `/web/action/run` and messaging stay blocked, because they can write.

Result of 29 December 2026:

| | without approvals | with 6 approved reads |
| --- | --- | --- |
| expected pages | 0 of 8 | 4 of 8 |
| expected APIs | 0 | 2 of 3 |
| expected entities | 0 of 4 | 1 of 4 (`ResPartner`) |

The first column comes from the first run, which failed right after login; even with a
successful login, without approvals the pages showed only their frame. Thresholds reached
(0.5 for pages), valid Blueprint, secret scan passed. The page expectations are those
written before the first run. The names of APIs and entities were corrected afterwards,
because they were not the ones Odoo uses.

The runs led to fixing:

- a failed run when the page after login was slow, although the server had already
  responded (`test_slow_submit.py`);
- reads through `POST` that could not be allowed (ADR-019);
- **writes by the landing page allowed together with the login**: Odoo was marking
  messages as read (ADR-014);
- entities inferred from JSON-RPC responses.

The same day, after learning to open the rows of lists (ADR-020), the expected pages found
rise to 5 of 8: a contact's detail page, `/odoo/contacts/{id}`, is reached. APIs and
entities do not change. The run led to fixing:

- rows recognised but never opened, because the menu used up all the interactions;
- a page read before the click had started the navigation (`test_records.py`).

Gitea and Juice Shop, repeated, give the same recalls as before.

On 30 December 2026, reading the models described by Odoo and the nested records
(ADR-022), the results become:

| | 29 December | 30 December |
| --- | --- | --- |
| expected pages | 5 of 8 | 6 of 8 |
| expected APIs | 2 of 3 | 2 of 3 |
| expected entities | 1 of 4 | 3 of 4 |
| entities found | 3 | 24 |
| references between entities | not counted | 59, of which 58 declared by Odoo |

Two test conditions changed: five demo orders are assigned to the user, because the initial
view shows only one's own, and the approval rounds go from 4 to 6. This is why the order's
detail page is reached. The final run counted 26 entities: two were duplicates derived from
the address of the detail pages. After fixing the defect, the numbers in the table come from
a new analysis of the same data.

Gitea and Juice Shop, repeated, lose nothing of what they found before.

The CRM is still open: it depends on `/web/action/run`, which can write and is therefore
not approved.

## Fourth target: Dolibarr

`validation/compose.dolibarr.yaml` starts Dolibarr 22.0.5 (pinned digest) with customers,
products, quotes, orders and invoices: a business application with server-rendered pages,
where `card.php?id=3` opens a record. The data is synthetic, created by
`validation/seeds/dolibarr.php`; the database is in memory.

```bash
python scripts/validate_realworld.py --target dolibarr
```

Results of 31 December 2026, with the same limit of 60 pages:

| | previous code | current code |
| --- | --- | --- |
| expected pages | 5 of 10 | 10 of 10 |
| expected entities | 0 of 5 | 5 of 5 |
| links that change data, not opened | 4 | 82 |

Valid Blueprint, secret scan passed. The runs led to fixing:

- detail pages told apart by a parameter, previously merged into a single page;
- links with an anti-forgery token, previously followed;
- list filters mistaken for fields of the record;
- tabs of a detail page mistaken for entities.

One duplicate is still open: the customer is `Societe` but also `Comm`, because it has two
detail pages in two folders.

## Fifth target: ERPNext

`validation/compose.erpnext.yaml` starts ERPNext 15.129.5 (pinned digest) with its demo
data: a business application built by the browser, where every document declares its own
type and has a code or a name as its address. The first start takes about 7 minutes and the
image takes about 4 GB. The database is lost when the containers stop.

```bash
python scripts/validate_realworld.py --target erpnext
```

Results of 31 December 2026:

| | first measurement | last measurement |
| --- | --- | --- |
| pages visited | 40 | 50 |
| expected APIs | 0 of 1 | 1 of 1 |
| expected entities | 2 of 5 | 4 of 5 |
| expected pages | different list | 6 of 7 |
| secret scan | **failed** | passed |

**The comparison is not like for like.** The conditions also changed between the two
measurements: the run starts from the list of orders and not from the home page, the limit
goes from 40 to 50 pages, more reads are approved and the list of expected pages was
rewritten. The improvement therefore does not come from the code alone.

The runs led to fixing:

- **an email saved in clear text**: ERPNext uses the user's address as a field name, and
  only values were redacted. Names are now redacted too. Analyses already saved are not
  cleaned up;
- pages read when only the frame was there: Replilab now also waits for the number of
  elements to stop changing, for 10 seconds at most;
- scripts, style sheets and images counted as APIs;
- records without `id`, lists with columns separate from values and detail pages with a
  code or a name in the address (ADR-022).

Invoices are still missing (`/app/sales-invoice` and `SalesInvoice`). The limit of 50 pages
left 185 unvisited: this is the probable cause, not verified. `user_settings.save` and
`create_dashboard_settings` are not approved, because they write.

## Regression check

With the same code, the other targets were repeated on 31 December 2026. The recalls are
the same as before:

| | expected pages (extended) | APIs | entities |
| --- | --- | --- | --- |
| Juice Shop | 0.833 | 1.0 | 1.0 |
| Gitea | 0.7 | none expected | 0.5 |
| Odoo | 0.75 | 0.667 | 0.75 |

## Safety rules for new targets

- pinned image and version, never `latest`;
- started locally or in a controlled environment, with synthetic data;
- no public site as a test dependency;
- exact authorised origin, writes disabled unless a person approves them;
- resettable target database;
- credentials generated at runtime, never committed;
- reports without raw evidence content or secrets;
- result archived with the target's version and the limits of the run.
