# ADR-018: accesso tramite un altro sito e finestre che coprono la pagina

[English](../../ADR/018-login-sites.md) · **Italiano**

**Stato:** accettato (2026-12-28)

**Contesto:** molte applicazioni fanno entrare le persone da un altro indirizzo
(SSO); ADR-016 non lo permetteva. Sulla prima applicazione reale, inoltre,
nessuna interazione riusciva: una finestra di benvenuto copriva i pulsanti.

**Decisione sull'accesso:** un target può avere ruolo `login`. Il browser può
aprirlo, ma Replilab non lo esplora e non ci avvia discovery.

- Pagine, schermate e risposte del sito di accesso non vengono salvate. Restano
  solo i suoi cookie, nello stato di sessione già cifrato.
- La richiesta alla persona dice a quale sito vanno i dati. Il modulo deve avere
  la stessa destinazione; i soli parametri dell'indirizzo possono cambiare.
- Si riparte sempre dalla pagina dell'applicazione, perché stato e codici del
  sito di accesso valgono una volta sola. Il codice di ritorno non viene salvato.
- Un indirizzo di accesso non autorizzato resta irraggiungibile, e la discovery
  spiega come aggiungerlo.

**Decisione sulle finestre:** se qualcosa copre il pulsante da premere, si prova
a chiuderlo con «Chiudi», «Rifiuta» o Esc, mai con «Accetta». «Ok» si usa solo se
il testo non parla di consenso. Una finestra con campi da compilare resta aperta.
Le scritture sono bloccate anche in questa fase, e l'evidenza dell'azione elenca
le finestre chiuse. Se non basta, l'azione risulta non eseguita.

**Scritture di sottofondo:** una richiesta che la pagina faceva già da sola, o il
canale di Socket.IO, resta bloccata ma non fa classificare il pulsante come
azione che scrive.

**Conseguenze:** pagine intermedie del sito di accesso, come la scelta
dell'account o la conferma dei permessi, non sono gestite. Neanche un pulsante
che apre l'accesso in una finestra separata.

**Verifica:** `test_login_site.py`, `test_overlays.py`.
