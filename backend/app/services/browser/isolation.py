"""Toglie alle pagine i canali che le route di Playwright non intercettano.

WebSocket, WebTransport, WebRTC e worker possono scrivere sul server senza passare
dal controllo delle richieste. Le funzioni restano presenti ma si comportano come una
connessione fallita, così la pagina può proseguire. Vale anche per le azioni approvate:
l'approvazione riguarda un invio HTTP, non un canale aperto.
`sendBeacon` e `keepalive` restano, ma come richieste normali: altrimenti partirebbero
mentre la pagina si chiude, quando le route non ci sono più.
"""

from playwright.async_api import Error, Page

_MARK = "__replilab_blocked"

ISOLATION_SCRIPT = """(() => {
  const mark = "MARK";
  if (Object.prototype.hasOwnProperty.call(window, mark)) return;
  const used = new Set();
  Object.defineProperty(window, mark, { value: () => [...used] });

  const replace = (name) => {
    if (!(name in window)) return;
    const Blocked = class extends EventTarget {
      constructor(url) {
        super();
        used.add(name);
        this.url = String(url ?? "");
        this.readyState = 3;
        this.port = { start() {}, close() {}, postMessage() {}, addEventListener() {} };
        setTimeout(() => {
          for (const type of ["error", "close"]) {
            const event = new Event(type);
            this.dispatchEvent(event);
            if (typeof this[`on${type}`] === "function") this[`on${type}`](event);
          }
        });
      }
      send() {}
      postMessage() {}
      close() {}
      terminate() {}
    };
    Object.assign(Blocked, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
    Object.defineProperty(Blocked, "name", { value: name });
    Object.defineProperty(window, name, { value: Blocked });
  };
  ["WebSocket", "WebSocketStream", "WebTransport", "RTCPeerConnection",
   "webkitRTCPeerConnection", "Worker", "SharedWorker"].forEach(replace);

  // Queste richieste sopravvivono alla pagina, quando nessuno le controlla più:
  // diventano richieste normali, che passano dal filtro e finiscono con la pagina.
  const send = window.fetch.bind(window);
  const plain = (input, init) => input instanceof Request && input.keepalive
    ? new Request(input, { ...init, keepalive: false }) : input;
  Object.defineProperty(window, "fetch", {
    configurable: true, writable: true,
    value: function fetch(input, init) {
      return send(plain(input, init), init && { ...init, keepalive: false });
    },
  });
  Object.defineProperty(Navigator.prototype, "sendBeacon", {
    configurable: true, writable: true,
    value: function sendBeacon(url, data) {
      send(url, { method: "POST", body: data, credentials: "include", mode: "no-cors" })
        .catch(() => {});
      return true;
    },
  });

  if (window.ServiceWorkerContainer) {
    Object.defineProperty(ServiceWorkerContainer.prototype, "register", {
      value: () => {
        used.add("ServiceWorker");
        return Promise.reject(new DOMException("Non disponibile", "SecurityError"));
      },
    });
  }
})()""".replace("MARK", _MARK)


async def blocked_channels(page: Page) -> list[str]:
    """Canali che la pagina ha provato a usare: solo informativo, la pagina può mentire."""
    known = {"WebSocket", "WebSocketStream", "WebTransport", "RTCPeerConnection"}
    known |= {"webkitRTCPeerConnection", "Worker", "SharedWorker", "ServiceWorker"}
    found: set[str] = set()
    for frame in page.frames:
        try:
            names = await frame.evaluate(f"() => window.{_MARK}?.() ?? []")
        except Error:
            continue  # frame chiuso nel frattempo
        found |= {name for name in names if name in known} if isinstance(names, list) else set()
    return sorted(found)
