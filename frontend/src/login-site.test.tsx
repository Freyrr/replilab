import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import type { Project, Run, Target } from "./api";
import { DiscoveryPage } from "./DiscoveryPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const target = (id: string, purpose: Target["purpose"]): Target => ({
  id,
  origin: `https://${id}.test`,
  start_url: `https://${id}.test/`,
  authorization_note: "",
  private_exception: false,
  purpose,
});
const PROJECT: Project = {
  id: "p1",
  name: "Negozio",
  description: "",
  writes_enabled: false,
  retention_days: null,
  targets: [target("app", "source"), target("sso", "login")],
};

function renderRuns(runs: Partial<Run>[]) {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json(runs)));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Routes>
          <Route element={<Outlet context={PROJECT} />}>
            <Route index element={<DiscoveryPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("un sito di accesso non si può esplorare", async () => {
  renderRuns([]);
  const options = (await screen.findAllByRole("option")).map((option) => option.textContent);
  expect(options.join()).toContain("app.test");
  expect(options.join()).not.toContain("sso.test");
});

test("la richiesta dice a quale sito vanno le credenziali", async () => {
  renderRuns([
    {
      id: "r1",
      target_origin: "https://app.test",
      target_purpose: "source",
      status: "waiting_for_human",
      role_label: "",
      stop_request: null,
      has_session: false,
      gaps: [],
      error: null,
      created_at: "2026-12-28T10:00:00Z",
      progress: { pending: 0, done: 1, failed: 0, skipped: 1 },
      human_request: {
        kind: "login",
        message: "Accedi",
        page_url: "https://app.test/secret",
        form_action: "https://sso.test/authenticate?login=1",
        fields: [{ name: "password", type: "password", label: "Password" }],
      },
    } as Partial<Run>,
  ]);
  const hint = await screen.findByText(/I dati vengono inviati solo a/);
  expect(hint.textContent).toContain("solo a https://sso.test, cifrati");
});
