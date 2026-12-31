# ADR-013: il confronto usa due discovery

[English](../../ADR/013-comparison-by-discovery.md) · **Italiano**

**Stato:** accettato (2026-12-27)

**Decisione:** la ricostruzione è un target con scopo `reconstruction`. Il
confronto riceve due discovery concluse, sorgente e ricostruzione, e verifica
pagine, accesso, titoli, moduli, pulsanti, API, processi e aspetto.

**Motivo:** le due applicazioni sono osservate con gli stessi strumenti e le
stesse regole di sicurezza, quindi il confronto è ripetibile.

**Limiti:** si confronta solo ciò che è stato osservato, con lo stesso ruolo.
La somiglianza visiva media i pixel: dati diversi abbassano il valore. Un
esito positivo non dimostra l'equivalenza delle due applicazioni.
