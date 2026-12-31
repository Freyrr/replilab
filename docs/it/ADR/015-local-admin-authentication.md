# ADR-015: autenticazione con amministratore locale

[English](../../ADR/015-local-admin-authentication.md) · **Italiano**

**Stato:** accettato (2026-12-28)

**Contesto:** la piattaforma gestisce credenziali del target, approvazioni di
scrittura ed evidenze potenzialmente riservate. L'uso previsto è locale, ma un
endpoint senza accesso renderebbe eccessivamente fragile anche questa modalità.

**Decisione:** esiste un solo amministratore locale. Il nome arriva da
`REPLILAB_ADMIN_USERNAME` e la password iniziale da `REPLILAB_ADMIN_PASSWORD`,
senza valore di default: se la password è assente o troppo corta il login non è
disponibile. La password è conservata solo come hash PBKDF2-HMAC-SHA256.
Cambiandola nella configurazione si ruota l'hash e si revocano le sessioni
precedenti. Se la configurazione è assente, troppo corta o usa un altro nome,
le sessioni esistenti non sono accettate. La password è passata solo al servizio
API, non al worker che elabora contenuto non attendibile.

Il browser riceve un cookie di sessione `HttpOnly` e `SameSite=strict`; nel
database resta solo l'impronta SHA-256 del token. Le richieste di modifica
richiedono anche un token CSRF derivato dalla sessione e non salvato nel
database. Le rotte di salute restano pubbliche; progetti, discovery, modello,
evidenze, blueprint e confronti richiedono la sessione.

Sono ammessi 5 tentativi falliti al minuto, contati in memoria dell'unico
processo API. Chi raggiunge la porta locale può quindi ritardare l'accesso
dell'amministratore, ma non indovinare la password a forza di tentativi.

**Conseguenze:** non ci sono ancora ruoli, gestione multiutente, inviti o
recupero password. La piattaforma resta pensata per un solo computer e non per
un'esposizione remota. Il login non tenta di aggirare MFA o CAPTCHA del target:
questa autenticazione riguarda soltanto Replilab.

**Verifica:** `test_auth.py` copre login, cookie, protezione delle rotte, CSRF,
logout, rotazione della password e migrazione. I test del frontend coprono
accesso negato, login, logout e uso della dashboard senza ricaricare la pagina.
