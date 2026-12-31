# ADR-011: una tabella per tutti i risultati

[English](../../ADR/011-findings-model.md) · **Italiano**

**Stato:** accettato (2026-12-27)

**Decisione:** funzionalità, regole, API, entità, processi, ruoli e permessi
stanno nella tabella `findings`, con attributi JSON validati da uno schema
Pydantic specifico per tipo. Le relazioni stanno in `relations`.

**Regole:**
- senza evidenze un risultato è sempre un'ipotesi;
- una nuova analisi aggiorna i risultati ma non annulla le decisioni umane;
- ogni revisione indica la versione letta: se è superata viene rifiutata;
- un permesso non visto è "non visto", non "negato".

**Motivo:** revisione, evidenze e storia sono uguali per tutti i tipi.
