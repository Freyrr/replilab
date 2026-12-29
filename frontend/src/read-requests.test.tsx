import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { ReadRequests } from "./ReadRequests";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const URL_READ = "https://erp.example.test/orders/search";

function show(approved: boolean) {
  const calls: { path: string; body: unknown }[] = [];
  const item = { id: "r1", url: URL_READ, page_url: "https://erp.example.test/", approved };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        const body = init.body ? JSON.parse(init.body as string) : null;
        calls.push({ path: url.replace(/^.*\/api\/v1/, ""), body });
        return Response.json({ ...item, approved: !approved, history: [] });
      }
      return Response.json([{ ...item, history: [] }]);
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ReadRequests projectId="p1" />
    </QueryClientProvider>,
  );
  return calls;
}

test("approva una lettura solo dopo la conferma", async () => {
  const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true);
  vi.stubGlobal("confirm", confirm);
  const calls = show(false);
  const button = await screen.findByRole("button", { name: `Approva ${URL_READ}` });
  fireEvent.click(button);
  expect(calls).toEqual([]);
  fireEvent.click(button);
  await waitFor(() => expect(calls).toHaveLength(1));
  expect(calls[0]).toEqual({
    path: "/projects/p1/read-requests/r1/approve",
    body: { read_only_confirmed: true },
  });
  expect(confirm.mock.calls[0]?.[0]).toContain("non può verificarlo");
});

test("revoca senza altre domande", async () => {
  const calls = show(true);
  fireEvent.click(await screen.findByRole("button", { name: `Revoca ${URL_READ}` }));
  await waitFor(() => expect(calls).toHaveLength(1));
  expect(calls[0]?.path).toBe("/projects/p1/read-requests/r1/revoke");
});
