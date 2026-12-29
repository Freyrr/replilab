import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";

afterEach(() => { cleanup(); sessionStorage.clear(); vi.unstubAllGlobals(); });

function start(state: { valid: boolean }) {
  const no = () => Response.json({ detail: "Accesso richiesto" }, { status: 401 });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const p = url.replace("/api/v1", "");
    if (p === "/health/ready") return Response.json({ status: "ok", database: "ok", migrations: "ok" });
    if (p === "/auth/logout") { state.valid = false; return new Response(null, { status: 204 }); }
    if (!state.valid) return no();
    if (p === "/auth/me") return Response.json({ username: "admin", role: "admin", csrf_token: "t" });
    return init?.method === "POST" ? Response.json({}, { status: 201 }) : Response.json([]);
  }));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter><App /></MemoryRouter></QueryClientProvider>);
  return client;
}

test("sessione scaduta durante l'uso: torna al login", async () => {
  const state = { valid: true }; start(state);
  fireEvent.change(await screen.findByLabelText("Nome"), { target: { value: "X" } });
  state.valid = false;
  fireEvent.click(screen.getByRole("button", { name: "Crea progetto" }));
  expect(await screen.findByRole("heading", { name: "Accesso a Replilab" })).toBeTruthy();
});

test("dopo l'uscita non restano utente e dati in memoria", async () => {
  const client = start({ valid: true });
  fireEvent.click(await screen.findByRole("button", { name: "Esci" }));
  await screen.findByRole("heading", { name: "Accesso a Replilab" });
  await waitFor(() => expect(screen.queryByRole("button", { name: "Esci" })).toBeNull());
  expect(client.getQueryData(["projects"])).toBeUndefined();
});
