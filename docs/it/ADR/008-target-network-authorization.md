# ADR-008: Autorizzazione di rete dei target

[English](../../ADR/008-target-network-authorization.md) · **Italiano**

**Stato:** accettato (2026-12-27)

**Decisione:** un target è un'origine esatta (schema, host e porta) che l'utente
dichiara di poter analizzare, indicando su quale base.

- Alla registrazione e prima di ogni navigazione il backend risolve l'host e
  controlla tutti gli IP: basta un indirizzo privato, locale o riservato perché
  l'origine sia rifiutata.
- Chromium è vincolato all'IP verificato e a quella porta
  (`--host-resolver-rules`). Ogni altro nome non si risolve, quindi redirect e
  DNS rebinding non portano fuori dal perimetro.
- Le eccezioni per ambienti di test stanno solo nella configurazione
  (`REPLILAB_PRIVATE_ORIGINS`), vuota per default. Gli indirizzi link-local,
  compresi i metadata endpoint, non sono mai ammessi.
- L'API richiede una sessione amministrativa, ma resta esposta solo su questo
  computer e rifiuta gli header `Host` estranei come difesa aggiuntiva.

**Conseguenze:** un sito che usa più IP viene visitato su uno solo, scelto in modo
deterministico. I domini internazionali vanno scritti in forma `xn--`.
