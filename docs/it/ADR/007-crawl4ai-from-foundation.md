# ADR-007: Crawl4AI fin dalla Foundation

[English](../../ADR/007-crawl4ai-from-foundation.md) · **Italiano**

**Stato:** accettato (2026-12-26)

**Decisione:** Crawl4AI è una dipendenza dalla Fase 0 ed è usato solo tramite
l'adapter `app/services/crawler`. Sta nel gruppo di dipendenze `browser`,
installato nell'immagine con Chromium e non in quella dell'API.

**Vincoli dell'adapter:**
- origini autorizzate esplicite (schema, host e porta), nessuna per default;
- Chromium risolve solo gli host autorizzati: il blocco vale anche per
  redirect e risorse secondarie;
- solo richieste `GET` e `HEAD`; le altre vengono interrotte;
- nessuna cache di Crawl4AI, per avere evidenze sempre fresche;
- funzioni stealth e anti-bot mai attivate. Crawl4AI installa `patchright` e
  `playwright-stealth` come dipendenze transitive, ma restano inutilizzate.

**Conseguenze:** Playwright e Crawl4AI convivono, quindi le regole di accesso
vanno mantenute in un punto solo. Crawl4AI vincola le versioni di alcune
dipendenze e rende pesante l'immagine browser.

**Aggiornamento:** il controllo degli IP e la protezione dal DNS rebinding sono
descritti in ADR-008.
