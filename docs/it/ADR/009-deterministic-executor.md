# ADR-009: esecutore Playwright deterministico al posto di Browser Use

[English](../../ADR/009-deterministic-executor.md) · **Italiano**

**Stato:** accettato (2026-12-27)

**Contesto:** la specifica propone Browser Use per l'esplorazione interattiva.
La versione 1.0.12 vincola versioni esatte di librerie già bloccate nel
progetto (tra cui Pydantic) e affida a un modello la scelta dei clic.

**Decisione:** le interazioni sono eseguite da codice Playwright dentro
l'adapter Crawl4AI. Il runner trova pulsanti e moduli, esegue da solo solo
quelli senza effetti e ferma ogni richiesta diversa da `GET` e `HEAD`.
Le azioni che scrivono richiedono l'opzione del progetto e un'approvazione
valida per una sola esecuzione.

**Conseguenze:** comportamento ripetibile e verificabile, senza costi di
modello. L'esplorazione non persegue obiettivi descritti a parole: ciò che non
raggiunge compare tra le lacune della run. Browser Use si può riconsiderare
come produttore di azioni *candidate*, mai come esecutore.
