# ADR-022: entities and references in business applications

**English** · [Italiano](../it/ADR/022-entities-in-business-applications.md)

**Status:** accepted (2026-12-30), extended to Dolibarr and ERPNext (2026-12-31)

**Context:** a business application shows a lot of information at once: an order contains
the customer, the lines, the products, the tags. Replilab derived a single entity per
response and recognised a reference only from names such as `customer_id`. In Odoo it
found one of the four expected entities, although the application itself sent the full
description of its own models.

**Decision:** there are four sources, all already present in what is observed. No extra
request is made.

- **Models described by the application:** if a response lists fields with name and type,
  Replilab keeps name, label, type, whether they are required, allowed values and the
  model they point to. Two shapes are recognised, the map of fields and the list of
  fields, with no rules for a specific product. They are read from the full body, because
  the redacted samples keep only part of it.
- **Records inside other records:** objects with an identifier, lists of objects and
  pairs such as `[7, "Azzurra"]` are references, up to four levels deep. The entity's name
  comes from the declaration, if there is one; otherwise from an entity with the same
  fields, if there is only one; otherwise from the field's name.
- **Several lists in the same response:** each one is an entity.
- **Server-rendered pages:** the columns of a table and the labels of a detail page are
  fields; if the cells lead to another detail page, they are references. Labels and the
  shape of the link are kept, never the values.

**Which record a page or a response shows:**

- **Parameter in the address:** `/orders/card.php?id=3` is the detail page of an order,
  like `/orders/3`. `id`, `uuid`, `pk`, `rowid` and `record` count; names such as `socid`
  only if the script is called `card`, `view`, `detail` or similar, because in a list they
  are filters. The entity's name comes from the folder.
- **Tabs:** in a folder that has a detail page, `/orders/note.php?id=3` is about the same
  order. The search fields of a list are not fields of the record.
- **Codes and names in the path:** `SAL-ORD-2026-00005`, `SKU004` and names with spaces,
  such as `/customer/Ditta%20Rossi`, count as a number does.
- **Records that declare their own type:** with `doctype` or `__typename` that is the
  type, and `name` identifies them if `id` is missing. Without a type, `name` is not
  enough.
- **Columns separate from values:** `{"keys": [...], "values": [[...]]}` becomes a list of
  records again; the model is the one asked for by the request.

A link that carries an anti-forgery token (`token`, `_csrf`, `_wpnonce`…) declares that
it changes data: it is not opened.

If a detail page has loaded the very record indicated by its address, the entity is the
API's: `/sales/7` does not add a second one with a different name.

**What is observed and what is not:** a field is observed only if it appears in a record.
Fields, states and links that are only declared stay inferred, and the relation says
whether it comes from a declaration. A model never seen and only mentioned does not
become an entity: the field carries its name in `references`.

**Consequences:** declared states appear in the life cycle even if no record has them.
The diagram shows at most 30 fields per entity, leaving out those only declared; the model
and the proposed schema have them all. Analyses already done do not change until the
discovery is repeated.

**Limits:** GraphQL, OData and OpenAPI descriptions are not read. An identifier with
another name is not recognised, except for `name` in records that declare their own type.
If a record's address is a single word, such as `/customer/Azzurra`, each detail page
stays a page of its own. Two detail pages of the same record in different folders give two
entities: in Dolibarr, `Comm` is `Societe`.

**Verification:** `test_entities.py`, `test_business_pages.py`, `test_data_helpers.py`,
`test_network_recorder.py`.
