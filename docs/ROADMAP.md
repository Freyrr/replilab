# Roadmap

**English** · [Italiano](it/ROADMAP.md)

Details and exit criteria: `PROJECT_SPEC.md`, section 16. All checks use the project's
own demo app, never public sites.

| Phase | Content | Status | Main check |
| --- | --- | --- | --- |
| 0 | Foundation | done | `scripts/check.py` |
| 1 | Discovery MVP | done | `test_discovery.py` |
| 2 | Hybrid Browser Exploration | done, without Browser Use (ADR-009) | `test_discovery.py` |
| 3 | Functional Intelligence | done | `test_analysis.py` |
| 4 | API Intelligence | done | `test_analysis.py` |
| 5 | Semantic Model | done, without Owlready2 (ADR-012) | `test_analysis.py` |
| 6 | Workflow Intelligence | done | `test_analysis.py` |
| 7 | Blueprint Generator | done | `test_blueprint.py` |
| 8 | Reconstruction & Comparison | done | `test_reconstruction.py` |
| 9 | Validation on real applications | in progress | `validate_realworld.py`: `juice-shop`, `gitea`, `odoo`, `dolibarr`, `erpnext` |

## Known limits
- Access is for a single local administrator: there are no roles, invitations or
  multi-user management. It must only be used on this computer.
- Real-world validation covers an SPA (Juice Shop), an application with
  server-rendered pages (Gitea) and three business applications (Odoo, Dolibarr,
  ERPNext), all local. A client's staging environment is still missing.
- Applications that read with `POST` show their data only after a person has declared
  those reads, one by one (ADR-019). GraphQL is not covered.
- If there is a login, half of the page limit is kept for after it; at the same
  distance from the start, one section at a time is visited. Of a list with several
  sort orders or pages, only a few examples are visited.
- API documentation (Swagger UI, ReDoc, RapiDoc) is reported but neither explored nor
  read. JSON, text files and archives are not pages.
- Screenshots stop at 10,000 pixels in height.
- Without APIs, an entity is inferred from a list with a detail page or from two detail
  pages; its fields, from the columns and labels of the pages.
- In business applications, Replilab reads the models the application describes and the
  records inside other records, within the limits of ADR-022 (`test_entities.py`).
- Generic clickable elements, such as a `div`, are recognised by `onclick` or by the
  hand cursor; of repeated ones, only the first two are tried.
- Rows, commands on a single record and multi-step forms are tried without writing,
  within the limits of ADR-020.
- For fields, Replilab records type, constraints, allowed values with their text,
  multiple choice and file types. Above 50 values it only records how many there are
  and keeps the first 50 codes. Fields that appear depending on a choice are not detected.
- Forms without `<form>` are recognised by the button that submits them:
  `type="submit"` or a name such as "Sign in", "Save", "Send" (`test_formless.py`).
  Their HTTP method stays unknown until a submission is observed.
- After login, public pages are visited once more: if they offer new commands, both the
  visitor's version and the signed-in version are kept.
- A button present on almost every page is tried only once.
- Emails, cards and tokens are redacted in texts and field names, not in screenshots.
  Addresses lose parameters containing an email; those with an email in the path are
  not visited.
- A sign-up form is not mistaken for a login if it asks for two passwords, or if the
  address or the field says so.
- For tables, Replilab records columns, sort orders, number of rows and the kind of
  detail page the cells lead to, not the data. Search, filters and pagination are
  recognised by parameter names in links, forms and API calls (`test_lists.py`):
  unusual names count as filters.
- Two-step login works if username and password are on the same site
  (`test_two_step_login.py`); links sent by email do not.
- APIs and CDNs at other addresses must be authorised as related services (ADR-016),
  and SSO login sites as such (ADR-018). Account selection, consent screens and login
  in a separate window are not handled.
- Windows that cover the page are closed only by refusing: if a site offers nothing but
  "Accept", its interactions are not run.
- The reconstruction is written by a person or a coding agent from the Blueprint: the
  platform plans and compares, it does not generate code.
- WebSockets and workers are blocked (ADR-014): sites that depend on them come out
  incomplete, and the run reports it.
- A `GET` that changes data on the server cannot be recognised from the browser.
- A discovery sees a single role: permissions need several discoveries.
- Language model providers: Ollama only; its suggestions are in Italian.
- The interface is in Italian and English, within the limits of ADR-021.

## Possible next steps
1. Try a client's authorised staging environment.
2. Recognise bulk actions, exports, fields that depend on others and lists that load
   while scrolling.
3. Read the OpenAPI specification published by the application, when there is one.
4. Add roles and user management, before any shared use.
