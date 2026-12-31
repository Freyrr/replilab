# ADR-014: isolamento dei canali del browser

[English](../../ADR/014-browser-channel-isolation.md) · **Italiano**

**Stato:** accettato (2026-12-27)

**Contesto:** il blocco delle scritture controllava le richieste HTTP viste da
Playwright. Una prova ha mostrato che WebSocket e SharedWorker lo aggiravano.

**Decisione:** in ogni finestra e frame, prima degli script della pagina,
`WebSocket`, `WebTransport`, `WebRTC`, `Worker` e `SharedWorker` sono sostituiti
da versioni che si comportano come una connessione fallita. La registrazione
dei service worker viene rifiutata. Vale anche durante le azioni approvate.

**Aggiornamento (2026-12-28):** anche il ripiego HTTP di Socket.IO viene bloccato
per intero, letture comprese. Bloccando solo le scritture, su Juice Shop il canale
si ricollegava di continuo e le letture in attesa occupavano tutte le connessioni
del browser: il login non partiva mai.

**Aggiornamento (2026-12-28, chiusura della pagina):** una prova ha mostrato che un
messaggio inviato alla chiusura (`pagehide` con `sendBeacon`) arrivava al server,
una volta per visita, perché le route non c'erano più. `sendBeacon` e `keepalive`
diventano richieste normali, soggette al filtro, e la pagina viene svuotata prima di
chiudere il browser.

**Aggiornamento (2026-12-29, pagina d'arrivo):** su Odoo, dopo l'accesso, la pagina
d'arrivo inviava scritture proprie, ammesse insieme a quella dell'accesso. Ora
l'approvazione vale fino alla risposta del server: dopo passano solo le
navigazioni, perché un sito di accesso può rimandare indietro con un modulo.
Nelle applicazioni a pagina singola non c'è una nuova pagina: lì le scritture
restano ammesse fino al termine dell'invio (`test_declared_reads.py`).

**Conseguenze:** i siti che caricano dati in tempo reale o tramite worker
risultano incompleti; la run lo riporta tra le lacune. Un `GET` che modifica
dati sul server resta possibile: nessun controllo nel browser può riconoscerlo.

**Verifica:** `test_overlays.py` per Socket.IO e per la chiusura; `test_write_channels.py`, con un server ostile e un controllo che
dimostra che ogni canale funziona senza protezione. WebTransport e WebRTC sono
bloccati ma non coperti da un server di prova.
