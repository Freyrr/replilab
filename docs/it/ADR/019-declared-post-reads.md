# ADR-019: letture tramite POST dichiarate da una persona

[English](../../ADR/019-declared-post-reads.md) · **Italiano**

**Stato:** accettato (2026-12-29)

**Contesto:** alcune applicazioni, tra cui molti gestionali, leggono i dati con
richieste `POST`. Replilab blocca ogni `POST`: su Odoo, dopo l'accesso, restava
solo la cornice delle pagine.

**Decisione:** il blocco resta la regola. Le `POST` fatte dagli script mentre una
pagina si apre finiscono in un elenco del progetto. Una persona può dichiararne
una di sola lettura, confermandolo, e da quel momento passa.

- Vale l'indirizzo esatto (origine e percorso), senza parametri: con dei
  parametri lo stesso percorso potrebbe fare altro, quindi non si può dichiarare.
- Vale solo per `fetch` e `XMLHttpRequest`. Navigazioni, invii di moduli e canali
  in tempo reale restano bloccati.
- Non compare nell'elenco ciò che parte da un pulsante (fanno eccezione le righe
  di un elenco, ADR-020), né una richiesta verso un
  sito di accesso o un'origine non autorizzata.
- L'elenco si può solo scegliere, non scrivere a mano, e ha al massimo 200 voci.
- Ogni approvazione e revoca resta registrata con data e autore. Una revoca vale
  dalla pagina successiva, anche a discovery avviata.
- Nel modello l'endpoint risulta dichiarato di sola lettura da una persona: è una
  dichiarazione, non un'osservazione.

**Rischi accettati:** Replilab non può verificare che una richiesta legga
soltanto. Se una dichiarazione è sbagliata, la scrittura avviene a ogni apertura
della pagina: va usata su ambienti di prova. Un server può inoltre rispondere
con un redirect 307 o 308, che il browser segue ripetendo la `POST` altrove
dentro i siti autorizzati: le route di Playwright non lo intercettano.

**Limiti:** non risolve GraphQL, dove letture e scritture condividono spesso lo
stesso indirizzo. Un'approvazione può far comparire nuove richieste: servono più
discovery.

**Verifica:** `test_declared_reads.py`, `test_policy.py`, `read-requests.test.tsx`.
