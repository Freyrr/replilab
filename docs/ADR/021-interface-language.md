# ADR-021: interface in Italian and English

**English** · [Italiano](../it/ADR/021-interface-language.md)

**Status:** accepted (2026-12-30)

**Context:** the project is public and the website also addresses English speakers, but
the app was only in Italian. Many texts originate in the backend and are already saved in
the database: gaps, names and descriptions of elements, errors.

**Decision:**

- **Data saved in Italian, translated on output.** API responses, errors and exports go
  through the `app/core/i18n_en.py` catalogue. The language changes immediately, without
  repeating analyses and without migrations. The worker always writes in Italian.
- **The choice is in a cookie**, `replilab_lang`: it also applies to files downloaded
  through a link. The interface writes it; the first time, the browser's language
  decides. Whoever uses the API without the cookie gets Italian, as before.
- **Interface:** the key of every text is the Italian one (`i18n-en.ts`); a text without
  a translation does not pass the type check.
- **The analysed site's contents are not translated.** Titles and labels are
  observations. Only names composed by Replilab are translated, such as "Details of
  orders".
- **Reviews:** confirming an element read in English does not save the translation in
  place of the original. Texts written by the person stay in their language.
- **Blueprint:** it is in the language of whoever generates it and does not change
  afterwards.
- **Documentation (2026-12-31):** the main version is in English. The Italian one is in
  `docs/it/` and in the `.it.md` files, and each page links to the other. A change goes
  into both.

**Rejected alternatives:** a translation library, unnecessary for two languages; saving
texts in two languages, which would have required analysing the projects again.

**Limits:** suggestions from language models and logs stay in Italian. A title of the
site identical to a name composed by Replilab, such as «Ricerca in …» ("Search in …"),
would be translated. The browser's technical messages are in English. Nothing checks
automatically that the two versions of the documentation say the same things.

**Verification:** `test_i18n.py`, `test_blueprint.py`, `language.test.tsx`.
