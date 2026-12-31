# ADR-017: scadenza dei dati raccolti

[English](../../ADR/017-data-retention.md) · **Italiano**

**Stato:** accettato (2026-12-28)

**Contesto:** schermate, DOM e risposte delle API possono contenere dati
riservati dell'applicazione analizzata. La specifica (sezione 14) chiede una
conservazione configurabile; finora si poteva solo eliminare l'intero progetto.

**Decisione:** ogni progetto può avere una durata in giorni, da 1 a 3650. Senza
durata, che è il valore iniziale, nulla viene eliminato. Il worker controlla
all'avvio e poi ogni ora, solo tra una discovery e l'altra.

- Scadono le discovery inattive da più giorni della durata, con pagine, azioni,
  prove, confronti, sessioni salvate e risultati intermedi dell'analisi.
  Valgono anche quelle sospese o in attesa; mai quelle in coda o al lavoro.
- Un Blueprint contiene le prove di tutte le discovery precedenti: scade con la
  prima di queste, anche se è recente. Si può esportare prima o ricreare dopo.
- I file si eliminano solo se nessun'altra prova li usa, e prima delle righe:
  se l'operazione si interrompe, al controllo successivo si riprova.
- Il modello viene ricalcolato sulle discovery rimaste. Gli elementi confermati
  o scartati da una persona restano, senza le prove eliminate e da rivedere.

**Conseguenze:** l'eliminazione non si può annullare, perciò l'interfaccia
chiede conferma. Nomi, descrizioni e attributi degli elementi confermati, e il
registro delle revisioni, restano fino all'eliminazione del progetto. Le copie
esportate e i backup del database non sono coperti.

**Verifica:** `test_retention.py`.
