import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import type { Project } from "./api";
import { App } from "./App";

const READY = { status: "ok", database: "ok", migrations: "ok" };
const AUTH = { username: "admin", role: "admin", csrf_token: "test-csrf" };
const TARGET = {
  id: "t1",
  origin: "https://example.test",
  start_url: "https://example.test/",
  authorization_note: "Mio sito",
  private_exception: false,
  purpose: "source" as const,
};

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

type Handler = (method: string, path: string, body: unknown) => Response | Promise<Response>;

function renderApp(path: string) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function renderAt(path: string, handler: Handler, authenticated = true) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const apiPath = url.replace("/api/v1", "");
    if (apiPath === "/auth/me") {
      return authenticated
        ? Response.json(AUTH)
        : Response.json({ detail: "Accesso richiesto" }, { status: 401 });
    }
    if (apiPath === "/auth/logout") return new Response(null, { status: 204 });
    if (apiPath.endsWith("/read-requests")) return Response.json([]);
    return handler(
      method,
      apiPath,
      typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  renderApp(path);
}

/** API minima in memoria, con un solo progetto. */
function fakeApi(project: Project | null, calls: string[] = []): Handler {
  return (method, path, body) => {
    if (path === "/health/ready") return Response.json(READY);
    if (method !== "GET") calls.push(`${method} ${path}`);
    if (method === "POST" && path === "/projects") {
      project = { id: "p1", writes_enabled: false, retention_days: null, targets: [], ...(body as { name: string; description: string }) };
      return Response.json(project, { status: 201 });
    }
    if (path === "/projects") return Response.json(project ? [project] : []);
    if (!project) return Response.json({ detail: "Progetto inesistente" }, { status: 404 });
    if (method === "POST") {
      project = { ...project, targets: [TARGET] };
      return Response.json(TARGET, { status: 201 });
    }
    if (method === "DELETE") {
      project = path.includes("targets") ? { ...project, targets: [] } : null;
      return new Response(null, { status: 204 });
    }
    return Response.json(project);
  };
}

const PROJECT: Project = {
  id: "p1",
  name: "Negozio",
  description: "",
  writes_enabled: false,
  retention_days: null,
  targets: [],
};

function fillTarget() {
  fireEvent.change(screen.getByLabelText("URL iniziale"), {
    target: { value: "https://example.test" },
  });
  fireEvent.change(screen.getByLabelText("Base dell'autorizzazione"), {
    target: { value: "Mio sito" },
  });
  fireEvent.click(screen.getByLabelText(/Confermo di essere autorizzato/));
  fireEvent.click(screen.getByRole("button", { name: "Autorizza target" }));
}

test("mostra il sistema funzionante", async () => {
  renderAt("/", fakeApi(null));
  expect(await screen.findByText("Aggiornate")).toBeTruthy();
  expect(await screen.findByText("Nessun progetto.")).toBeTruthy();
});

test("mostra il database non raggiungibile anche con un 503", async () => {
  renderAt("/", (_, path) =>
    path === "/health/ready"
      ? Response.json(
          { status: "degraded", database: "unavailable", migrations: "unknown" },
          { status: 503 },
        )
      : Response.json([]),
  );
  expect(await screen.findByText("Non raggiungibile")).toBeTruthy();
});

test.each([
  ["rete assente", () => Promise.reject(new TypeError("rete"))],
  ["risposta 502", () => new Response("", { status: 502 })],
  ["corpo non valido", () => Response.json({ altro: true })],
])("segnala l'API non raggiungibile: %s", async (_, health) => {
  renderAt("/", (_method, path) => (path === "/health/ready" ? health() : Response.json([])));
  expect((await screen.findByRole("alert")).textContent).toContain("API non raggiungibile");
});

test("senza sessione mostra il login invece dei dati", async () => {
  renderAt("/", fakeApi(null), false);
  expect(await screen.findByRole("heading", { name: "Accesso a Replilab" })).toBeTruthy();
  expect(screen.queryByText("Nessun progetto.")).toBeNull();
});

test("il login apre la dashboard senza ricaricare la pagina", async () => {
  const sent: unknown[] = [];
  const projects = fakeApi(null);
  renderAt(
    "/",
    (method, path, body) => {
      if (path === "/auth/login") {
        sent.push(body);
        return Response.json(AUTH);
      }
      return projects(method, path, body);
    },
    false,
  );
  fireEvent.change(await screen.findByLabelText("Nome utente"), { target: { value: "admin" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "segreta" } });
  fireEvent.click(screen.getByRole("button", { name: "Accedi" }));
  expect(await screen.findByText("Nessun progetto.")).toBeTruthy();
  expect(sent).toEqual([{ username: "admin", password: "segreta" }]);
});

test("logout chiude la sessione e rimanda al login", async () => {
  let loggedIn = true;
  let csrfHeader: string | undefined;
  const projects = fakeApi(null);
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const apiPath = url.replace("/api/v1", "");
    if (apiPath === "/auth/me") {
      return loggedIn
        ? Response.json(AUTH)
        : Response.json({ detail: "Accesso richiesto" }, { status: 401 });
    }
    if (apiPath === "/auth/logout") {
      csrfHeader = (init?.headers as Record<string, string>)["X-CSRF-Token"];
      loggedIn = false;
      return new Response(null, { status: 204 });
    }
    return projects(
      method,
      apiPath,
      typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  renderApp("/");

  fireEvent.click(await screen.findByRole("button", { name: "Esci" }));
  expect(await screen.findByRole("heading", { name: "Accesso a Replilab" })).toBeTruthy();
  expect(csrfHeader).toBe("test-csrf");
});

test("crea un progetto e apre la sua pagina", async () => {
  renderAt("/", fakeApi(null));
  fireEvent.change(await screen.findByLabelText("Nome"), { target: { value: "Negozio" } });
  fireEvent.click(screen.getByRole("button", { name: "Crea progetto" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Negozio" })).toBeTruthy();
});

test("autorizza e revoca un target", async () => {
  const calls: string[] = [];
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  renderAt("/projects/p1", fakeApi(PROJECT, calls));
  await screen.findByRole("heading", { level: 1, name: "Negozio" });
  fillTarget();
  const revoke = await screen.findByRole("button", { name: "Revoca https://example.test" });

  fireEvent.click(revoke);
  expect(calls).toEqual(["POST /projects/p1/targets"]);
  confirm.mockReturnValue(true);
  fireEvent.click(revoke);
  expect(await screen.findByText(/Nessun target/)).toBeTruthy();
});

test("mostra il motivo del rifiuto di un target", async () => {
  const api = fakeApi(PROJECT);
  renderAt("/projects/p1", (method, path, body) =>
    method === "POST"
      ? Response.json({ detail: "L'host punta a una rete privata" }, { status: 422 })
      : api(method, path, body),
  );
  await screen.findByRole("heading", { level: 1, name: "Negozio" });
  fillTarget();
  expect((await screen.findByRole("alert")).textContent).toContain("rete privata");
});

test("elimina il progetto solo dopo conferma", async () => {
  const calls: string[] = [];
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  renderAt("/projects/p1", fakeApi(PROJECT, calls));
  const button = await screen.findByRole("button", { name: "Elimina progetto" });
  fireEvent.click(button);
  expect(calls).toEqual([]);
  confirm.mockReturnValue(true);
  fireEvent.click(button);
  expect(await screen.findByText("Nessun progetto.")).toBeTruthy();
  expect(calls).toEqual(["DELETE /projects/p1"]);
});

test("segnala un progetto inesistente", async () => {
  renderAt("/projects/zzz", fakeApi(null));
  expect((await screen.findByRole("alert")).textContent).toBe("Progetto inesistente");
});

const RUN = {
  id: "r1",
  target_origin: "https://example.test",
  target_purpose: "source",
  status: "waiting_for_human",
  role_label: "admin",
  stop_request: null,
  human_request: {
    kind: "login",
    message: "Accedi per esplorare l'area riservata.",
    page_url: "https://example.test/login",
    form_action: "https://example.test/login",
    fields: [{ name: "pw", type: "password", label: "Password" }],
  },
  has_session: false,
  gaps: ["2 pagine non acquisite per errore"],
  error: null,
  created_at: "2026-01-01T00:00:00Z",
  progress: { pending: 0, done: 3, failed: 2, skipped: 0 },
};

/** Risponde ai percorsi elencati e registra le richieste di scrittura. */
function routes(answers: Record<string, unknown>, sent: [string, unknown][] = []): Handler {
  return (method, path, body) => {
    if (path === "/projects/p1") return Response.json({ ...PROJECT, writes_enabled: true });
    if (method !== "GET") sent.push([`${method} ${path}`, body]);
    return path in answers
      ? Response.json(answers[path])
      : Response.json({ detail: `Percorso inatteso: ${path}` }, { status: 404 });
  };
}

test("inoltra i dati di accesso richiesti dalla discovery", async () => {
  const sent: [string, unknown][] = [];
  renderAt(
    "/projects/p1/discovery",
    routes({ "/projects/p1/discovery-runs": [RUN], "/discovery-runs/r1/human-input": RUN }, sent),
  );
  const password = await screen.findByLabelText("Password");
  expect(password.getAttribute("type")).toBe("password");
  fireEvent.change(password, { target: { value: "prova" } });
  fireEvent.click(screen.getByRole("button", { name: "Invia" }));
  await vi.waitFor(() =>
    expect(sent).toEqual([["POST /discovery-runs/r1/human-input", { values: { pw: "prova" } }]]),
  );
});

test("un'azione parte solo dopo l'approvazione esplicita", async () => {
  const sent: [string, unknown][] = [];
  const action = {
    id: "a1",
    run_id: "r1",
    kind: "submit",
    label: "Crea",
    page_url: "https://example.test/new",
    method: "POST",
    endpoint: "/orders",
    fields: [
      { name: "note", type: "text", label: "Nota", required: true, max_length: 9, options: [] },
    ],
    status: "candidate",
    result: {},
  };
  renderAt(
    "/projects/p1/actions",
    routes({ "/projects/p1/actions": [action], "/actions/a1/approve": action }, sent),
  );
  fireEvent.click(await screen.findByRole("button", { name: "Prepara Crea" }));
  expect(sent).toEqual([]);
  fireEvent.change(screen.getByLabelText("Nota"), { target: { value: "ciao" } });
  fireEvent.click(screen.getByRole("button", { name: "Approva ed esegui" }));
  await vi.waitFor(() =>
    expect(sent).toEqual([["POST /actions/a1/approve", { values: { note: "ciao" } }]]),
  );
});

test("la proposta del modello si applica solo se una persona la conferma", async () => {
  const sent: [string, unknown][] = [];
  const finding = {
    id: "f1",
    kind: "feature",
    key: "view:/x",
    name: "Pagina x",
    description: "",
    status: "observed",
    needs_review: true,
    version: 3,
    evidence: ["e1"],
    attributes: { suggestion: { name: "Elenco", description: "Mostra.", model: "m" } },
  };
  renderAt(
    "/projects/p1/model",
    routes({ "/projects/p1/findings": [finding], "/reviews": finding }, sent),
  );
  fireEvent.click(await screen.findByRole("button", { name: "Valuta Pagina x" }));
  fireEvent.click(screen.getByRole("button", { name: "Usa proposta" }));
  expect(sent).toEqual([]);
  fireEvent.click(screen.getByRole("button", { name: "Conferma" }));
  await vi.waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]![1]).toMatchObject({ version: 3, decision: "verified", name: "Elenco" });
});

test("di un'entità si leggono i campi e i loro riferimenti", async () => {
  const field = { types: ["integer"], required: false, status: "inferred" };
  const entity = {
    id: "f2",
    kind: "entity",
    key: "entity:SaleOrder",
    name: "SaleOrder",
    description: "",
    status: "inferred",
    needs_review: true,
    version: 1,
    evidence: ["e1"],
    attributes: {
      attributes: [
        { ...field, name: "partner_id", label: "Cliente", required: true, references: "ResPartner" },
        { ...field, name: "tag_ids", references: "CrmTag", many: true },
        { ...field, name: "state", values: ["draft", "sale"] },
      ],
    },
  };
  renderAt("/projects/p1/model", routes({ "/projects/p1/findings": [entity] }, []));
  await screen.findByRole("option", { name: "Entità (1)" });
  fireEvent.change(screen.getByLabelText("Tipo"), { target: { value: "entity" } });
  fireEvent.click(await screen.findByText(/Dettagli ed evidenze/));
  const rows = screen.getAllByRole("row").map((row) => row.textContent);
  expect(rows[1]).toMatch(/partner_id \* Cliente.*ResPartner/);
  expect(rows[2]).toContain("CrmTag (più di uno)");
  expect(rows[3]).toContain("draft, sale");
});
