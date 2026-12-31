# ADR-020: rows, commands on a single record and multi-step forms

**English** · [Italiano](../it/ADR/020-rows-and-steps.md)

**Status:** accepted (2026-12-29)

**Context:** in business applications many features are not in a link or a form: you open
a record by pressing its row, you act from a button or a menu in the row, you fill in a
form one step at a time.

**Decision:** Replilab tries them with writes always blocked.

- **Rows:** at most two rows of each list are pressed, at a point without checkboxes,
  links or buttons. Rows get at most half of the allowed interactions. The name of the
  action does not contain the record's data. If a click discovers new pages, those and
  their rows are visited before the other buttons: a long menu must not use up all the
  interactions.
- **Commands on the record:** a button repeated in every row counts once. If it opens a
  menu, its items are tried, one level deep only. Those whose name suggests an effect,
  such as "Delete", are never pressed without approval.
- **Multi-step forms:** they are filled in with made-up values, stopping before the
  button that submits. If a step has to write to the server, Replilab stops there and the
  discovery reports it. The submission is a single action, with the fields of all steps:
  it is approved with values chosen by the person. Before the last button, writes stay
  blocked even then, and if the form has changed nothing is sent.
- **`POST` reads started by a row:** they appear in the ADR-019 list, marked as started
  by a row. Those started by other buttons do not.

**Accepted risks:** the made-up values may end up in `GET` requests, for example a
validity check. A `GET` that changes data cannot be recognised.

**Limits:** at most two forms per page and eight steps are walked, only if the button has
a name such as "Avanti", "Continua" or "Next". A single path is followed: steps that
depend on a different choice are not seen. Fields built in JavaScript and files are
described, but not filled in.

**Verification:** `test_records.py`.
