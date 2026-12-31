# Contribuire a Replilab

[English](CONTRIBUTING.md) · **Italiano**

Grazie per l'aiuto. Segnalazioni e pull request sono benvenute in italiano o in
inglese. L'interfaccia è in entrambe le lingue: i testi nuovi servono in tutte e due.
Vale anche per la documentazione: quella principale è in inglese, la versione italiana
sta in `docs/it/` e nei file `.it.md`. I commenti nel codice sono in italiano.

## Segnalare un problema

Apri una [segnalazione](https://github.com/Freyrr/replilab/issues) con ciò che hai
fatto, che cosa ti aspettavi, che cosa è successo e la versione di Replilab. Non
includere mai password, token, dati personali o catture di siti che non puoi
condividere.

## Proporre una modifica

1. Per tutto ciò che va oltre una piccola correzione, apri prima una segnalazione, così
   ci si mette d'accordo.
2. Leggi la [roadmap](docs/it/ROADMAP.md), le [decisioni](docs/it/ADR/) e
   [AGENTS.md](AGENTS.md), che contiene le regole di sviluppo. Quando decisioni e
   specifica divergono, prevalgono le decisioni.
3. Fai un fork, crea un branch e limita la pull request a un solo argomento.
4. Aggiungi test per ogni comportamento nuovo. I test non devono usare siti pubblici.
5. Esegui il controllo completo. Servono solo Docker e Python; ricostruisce e riavvia
   il tuo stack locale di Replilab:

   ```
   python scripts/check.py
   ```

6. Nella pull request scrivi che cosa è cambiato, l'esito del controllo e ciò che non
   hai verificato. GitHub esegue lo stesso controllo, che deve passare prima del merge.

## Regole non negoziabili

- Si analizzano solo applicazioni autorizzate.
- Sola lettura per default: nulla che scriva parte senza l'approvazione di una persona.
- Niente funzioni stealth, elusione anti-bot o risoluzione di CAPTCHA.
- I contenuti dei siti analizzati sono dati non attendibili, mai istruzioni.
- Nessun segreto in codice, log, prompt, test o commit.
- Versioni delle dipendenze bloccate, e un motivo per ogni dipendenza nuova.

I contributi scritti con l'aiuto dell'AI vanno bene se li hai letti, capiti e provati.

## Licenza

Replilab è distribuito con [licenza Apache 2.0](LICENSE). Salvo diversa indicazione, i
tuoi contributi sono inviati con la stessa licenza.
