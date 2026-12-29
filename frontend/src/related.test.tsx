import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { TableSummary } from "./PagesPage";
import { TargetForm } from "./TargetForm";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("autorizza un servizio collegato con la sua dichiarazione", async () => {
  const bodies: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init?: RequestInit) => {
      bodies.push(JSON.parse(init?.body as string));
      return Response.json({}, { status: 201 });
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <TargetForm projectId="p1" />
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByLabelText("URL iniziale"), {
    target: { value: "https://api.example.test" },
  });
  fireEvent.change(screen.getByLabelText("Ruolo del sito"), { target: { value: "resource" } });
  fireEvent.change(screen.getByLabelText("Base dell'autorizzazione"), {
    target: { value: "API del mio sito" },
  });
  fireEvent.click(screen.getByLabelText(/l'applicazione usa questo servizio/));
  fireEvent.click(screen.getByRole("button", { name: "Autorizza target" }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toMatchObject({ purpose: "resource", authorization_confirmed: true });
});

test("descrive colonne e ordinamenti di una tabella", () => {
  const { container } = render(
    <TableSummary
      table={{
        selector: "table",
        caption: "Articoli",
        rows: 2,
        columns: [
          { label: "Nome", sortable: true, sorted: "ascending" },
          { label: "Prezzo", sortable: false, sorted: "" },
        ],
      }}
    />,
  );
  expect(container.textContent).toBe(
    "Tabella: Articoli (2 righe). Colonne: Nome (ordinabile), Prezzo",
  );
});
