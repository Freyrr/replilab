# ADR-020: righe, comandi sul singolo record e moduli a passaggi

[English](../../ADR/020-rows-and-steps.md) · **Italiano**

**Stato:** accettato (2026-12-29)

**Contesto:** nei gestionali molte funzioni non stanno in un link o in un modulo:
si apre un record premendo la sua riga, si agisce da un pulsante o da un menu
nella riga, si compila un modulo un passaggio alla volta.

**Decisione:** Replilab le prova con le scritture sempre bloccate.

- **Righe:** di ogni elenco si premono al massimo due righe, in un punto senza
  caselle, link o pulsanti. Le righe hanno al massimo metà delle interazioni
  ammesse. Il nome dell'azione non contiene i dati del record. Se un clic scopre
  nuove pagine, si visitano quelle e le loro righe prima degli altri pulsanti: un
  menu lungo non deve consumare tutte le interazioni.
- **Comandi sul record:** un pulsante ripetuto in ogni riga conta una volta. Se
  apre un menu se ne provano le voci, per un solo livello. Quelli il cui nome
  indica un effetto, come «Elimina», non si premono mai senza approvazione.
- **Moduli a passaggi:** si compilano con valori finti e ci si ferma prima del
  pulsante che invia. Se un passaggio deve scrivere sul server, ci si ferma lì e
  la discovery lo segnala. L'invio è una sola azione, con i campi di tutti i
  passaggi: si approva con valori scelti dalla persona. Prima dell'ultimo
  pulsante le scritture restano bloccate anche allora, e se il modulo è cambiato
  non si invia nulla.
- **Letture `POST` nate da una riga:** compaiono nell'elenco dell'ADR-019,
  indicando che sono partite da una riga. Quelle nate da altri pulsanti no.

**Rischi accettati:** i valori finti possono finire in richieste `GET`, per
esempio un controllo di validità. Un `GET` che modifica dati non è riconoscibile.

**Limiti:** si percorrono al massimo due moduli per pagina e otto passaggi, solo
se il pulsante ha un nome come «Avanti», «Continua» o «Next». Si segue un solo
percorso: i passaggi che dipendono da una scelta diversa non si vedono. I campi
costruiti in JavaScript e i file si descrivono, ma non si compilano.

**Verifica:** `test_records.py`.
