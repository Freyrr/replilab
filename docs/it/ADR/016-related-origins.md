# ADR-016: servizi collegati all'applicazione

[English](../../ADR/016-related-origins.md) · **Italiano**

**Stato:** accettato (2026-12-27)

**Contesto:** molte applicazioni caricano script da una CDN o usano API su un
altro indirizzo. Erano bloccati senza avviso e la pagina risultava vuota.

**Decisione:** un target può avere ruolo `resource`. Le pagine
dell'applicazione possono caricarne i contenuti, ma Replilab non lo naviga e
non ci avvia discovery. L'utente lo autorizza con una dichiarazione propria;
valgono gli stessi controlli di rete di ADR-008. Ogni altra origine resta
bloccata e compare tra le lacune della run (al massimo dieci).

- Le scritture verso un servizio collegato seguono le stesse regole: bloccate,
  salvo l'accesso e le azioni approvate.
- Gli invii verso origini non autorizzate, come le statistiche, restano sempre
  bloccati e non fanno classificare un pulsante come azione di scrittura.
- I percorsi dei servizi collegati comprendono l'origine; il contratto OpenAPI
  indica il loro server. Il confronto con la ricostruzione ignora l'origine.

**Conseguenze:** un servizio collegato non si può navigare. Per l'accesso tramite
un altro indirizzo (SSO) c'è un ruolo distinto: vedi ADR-018.
