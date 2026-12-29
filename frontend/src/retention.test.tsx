import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import type { Project } from "./api";
import { ProjectPage } from "./ProjectPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const PROJECT: Project = {
  id: "p1",
  name: "Negozio",
  description: "Nota",
  writes_enabled: true,
  retention_days: 45,
  targets: [],
};

function renderProject() {
  const bodies: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/read-requests")) return Response.json([]);
      bodies.push(JSON.parse(init?.body as string));
      return Response.json(PROJECT);
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Routes>
          <Route element={<Outlet context={PROJECT} />}>
            <Route index element={<ProjectPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return bodies;
}

test("la scadenza si imposta solo dopo una conferma e lascia il resto uguale", async () => {
  const bodies = renderProject();
  const select = screen.getByLabelText<HTMLSelectElement>("Elimina i dati raccolti");
  expect(select.value).toBe("45");

  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  fireEvent.change(select, { target: { value: "30" } });
  expect(confirm.mock.calls[0]?.[0]).toContain("Non si può annullare");
  expect(bodies).toEqual([]);

  confirm.mockReturnValue(true);
  fireEvent.change(select, { target: { value: "30" } });
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toEqual({
    name: "Negozio",
    description: "Nota",
    writes_enabled: true,
    retention_days: 30,
  });
});

test("cambiare le azioni con effetti non tocca la scadenza", async () => {
  const bodies = renderProject();
  fireEvent.click(screen.getByLabelText(/Consenti azioni con effetti/));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toMatchObject({ writes_enabled: false, retention_days: 45 });
});
