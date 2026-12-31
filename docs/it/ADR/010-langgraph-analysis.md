# ADR-010: LangGraph solo per l'analisi

[English](../../ADR/010-langgraph-analysis.md) · **Italiano**

**Stato:** accettato (2026-12-27)

**Decisione:** la discovery è una coda su PostgreSQL gestita dal worker.
LangGraph coordina gli analizzatori (funzionale, API, semantico, processi), la
sintesi e il salvataggio, con checkpoint nello schema `langgraph`.

**Motivo:** la coda rende la discovery sospendibile pagina per pagina senza
serializzare un browser. Il grafo permette di riprendere un'analisi interrotta
senza ripetere i nodi già conclusi.

**Ruolo del modello linguistico:** gli analizzatori sono deterministici. Il
modello, se configurato, propone solo nomi e descrizioni in un campo separato
(`suggestion`), applicati solo da una persona. Ha un tempo massimo totale; un
errore o un ritardo non ferma l'analisi.
