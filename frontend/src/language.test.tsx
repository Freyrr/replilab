import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";
import { getLanguage, setLanguage, t } from "./i18n";
import { EN } from "./i18n-en";

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("le traduzioni usano gli stessi valori", () => {
  const names = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();
  for (const [italian, english] of Object.entries(EN)) {
    expect(names(english), italian).toEqual(names(italian));
  }
});

test("la prima volta decide la lingua del browser", () => {
  document.cookie = "replilab_lang=; path=/; max-age=0";
  const browser = vi.spyOn(navigator, "language", "get");
  browser.mockReturnValue("it-IT");
  expect(getLanguage()).toBe("it");
  browser.mockReturnValue("de-DE");
  expect(getLanguage()).toBe("en");
});

test("i valori non vengono tradotti", () => {
  setLanguage("en");
  expect(t("Valuta {name}", { name: "Pagine" })).toBe("Review Pagine");
});

test("il pulsante cambia lingua, la ricorda e rilegge i dati", async () => {
  const fetchMock = vi.fn(async (url: string) => {
    if (url.endsWith("/auth/me")) {
      return Response.json({ username: "admin", role: "admin", csrf_token: "x" });
    }
    if (url.endsWith("/projects")) return Response.json([]);
    return Response.json({ status: "ok", database: "ok", migrations: "ok" });
  });
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Nessun progetto.")).toBeTruthy();
  const reads = () => fetchMock.mock.calls.filter(([url]) => url.endsWith("/projects")).length;
  const before = reads();

  fireEvent.click(screen.getByRole("button", { name: "English" }));

  expect(await screen.findByText("No projects.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Sign out" })).toBeTruthy();
  expect(screen.queryByText("Nuovo progetto")).toBeNull();
  expect(document.documentElement.lang).toBe("en");
  expect(document.cookie).toContain("replilab_lang=en");
  await vi.waitFor(() => expect(reads()).toBeGreaterThan(before));

  fireEvent.click(screen.getByRole("button", { name: "Italiano" }));
  expect(await screen.findByText("Nessun progetto.")).toBeTruthy();
});
