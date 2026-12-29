import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, Outlet, RouterProvider } from "react-router";
import { expect, test, vi } from "vitest";

import { ActionsPage } from "./ActionsPage";

const base = { required: false, max_length: null, options: [] };
const action = {
  id: "a1",
  kind: "submit",
  label: "Salva scheda",
  page_url: "http://app/scheda",
  method: "POST",
  endpoint: "/schede",
  status: "candidate",
  result: {},
  fields: [
    {
      ...base,
      name: "stato",
      type: "select",
      label: "Stato",
      options: ["1", "2"],
      option_labels: ["Bozza", "Attivo"],
    },
    {
      ...base,
      name: "reparti",
      type: "select",
      label: "Reparti",
      options: ["v", "a", "m"],
      multiple: true,
    },
    {
      ...base,
      name: "citta",
      type: "text",
      label: "Città",
      options: ["Roma"],
      suggested: true,
    },
    { ...base, name: "ok", type: "checkbox", label: "Accetto" },
    {
      ...base,
      name: "sconto",
      type: "number",
      label: "Sconto",
      min: "0",
      max: "50",
      step: "5",
    },
    {
      ...base,
      name: "paese",
      type: "combobox",
      label: "Paese",
      options: ["it"],
      custom: true,
    },
  ],
};

test("ogni tipo di campo ha il suo controllo", async () => {
  const sent: unknown[] = [];
  vi.stubGlobal("fetch", async (_: string, init?: RequestInit) => {
    if (init?.method === "POST") sent.push(JSON.parse(String(init.body)));
    return Response.json(init?.method === "POST" ? action : [action]);
  });
  const project = { id: "p1", writes_enabled: true };
  const router = createMemoryRouter([
    {
      path: "/",
      element: <Outlet context={project} />,
      children: [{ index: true, element: <ActionsPage /> }],
    },
  ]);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Prepara Salva scheda" }),
  );

  fireEvent.change(screen.getByLabelText("Stato"), { target: { value: "2" } });
  expect(screen.getByRole("option", { name: "Attivo" })).toBeTruthy();
  const teams = screen.getByLabelText<HTMLSelectElement>("Reparti");
  for (const option of teams.options) option.selected = option.value !== "a";
  fireEvent.change(teams);
  // Un valore suggerito non è un vincolo.
  fireEvent.change(screen.getByLabelText("Città"), {
    target: { value: "Bari" },
  });
  fireEvent.click(screen.getByLabelText("Accetto"));
  expect(screen.getByLabelText("Sconto").getAttribute("step")).toBe("5");
  expect(screen.getByText("«Paese» non si può compilare da qui.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Approva ed esegui" }));

  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toEqual({
    values: { stato: "2", reparti: "v\nm", citta: "Bari", ok: "true" },
  });
});
