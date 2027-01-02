import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useLocale } from "../i18n";
import { mockFetch, renderWithProviders } from "../test/render";
import { HeardElsewhereSetting } from "./HeardElsewhereSetting";

beforeEach(() => {
  useLocale.setState({ locale: "en" });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("deletes an imported history after a question", async () => {
  let songs = 1200;
  const forget = vi.fn(() => {
    songs = 0;
    return new Response(null, { status: 204 });
  });
  mockFetch({ "GET /api/explore/heard": () => ({ songs, plays: 5000 }), "DELETE /api/explore/heard": forget });
  renderWithProviders(<HeardElsewhereSetting />);
  expect(await screen.findByText(/1,200 songs with 5,000 plays/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(forget).not.toHaveBeenCalled();
  fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(screen.queryByText("Heard in other apps")).toBeNull());
  expect(forget).toHaveBeenCalled();
});
