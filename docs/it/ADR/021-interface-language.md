# ADR-021: interfaccia in italiano e in inglese

[English](../../ADR/021-interface-language.md) · **Italiano**

**Stato:** accettato (2026-12-30)

**Contesto:** il progetto è pubblico e il sito si rivolge anche a chi parla
inglese, ma l'app era solo in italiano. Molti testi nascono nel backend e sono
già salvati nel database: lacune, nomi e descrizioni degli elementi, errori.

**Decisione:**

- **Dati salvati in italiano, traduzione in uscita.** Risposte dell'API, errori
  ed esportazioni passano dal catalogo `app/core/i18n_en.py`. La lingua si cambia
  subito, senza ripetere le analisi e senza migrazioni. Il worker scrive sempre in
  italiano.
- **Scelta in un cookie**, `replilab_lang`: vale anche per i file scaricati con un
  link. Lo scrive l'interfaccia; la prima volta decide la lingua del browser. Chi
  usa l'API senza cookie riceve l'italiano, come prima.
- **Interfaccia:** la chiave di ogni testo è l'italiano (`i18n-en.ts`); un testo
  senza traduzione non supera il controllo dei tipi.
- **I contenuti del sito analizzato non si traducono.** Titoli ed etichette sono
  osservazioni. Si traducono solo i nomi composti da Replilab, come «Dettaglio di
  orders».
- **Revisioni:** confermare un elemento letto in inglese non salva la traduzione
  al posto dell'originale. I testi scritti dalla persona restano nella sua lingua.
- **Blueprint:** è nella lingua di chi lo genera e non cambia dopo.
- **Documentazione (2026-12-31):** la versione principale è in inglese. Quella italiana
  sta in `docs/it/` e nei file `.it.md`, e ogni pagina rimanda all'altra. Una modifica
  va fatta in entrambe.

**Alternative scartate:** una libreria di traduzione, superflua per due lingue;
salvare i testi in due lingue, che avrebbe richiesto di rianalizzare i progetti.

**Limiti:** le proposte dei modelli linguistici e i log restano in italiano. Un titolo del sito identico a un nome composto da Replilab, come
«Ricerca in …», verrebbe tradotto. I messaggi tecnici del browser sono in inglese.
Nessun controllo automatico verifica che le due versioni della documentazione dicano le
stesse cose.

**Verifica:** `test_i18n.py`, `test_blueprint.py`, `language.test.tsx`.
