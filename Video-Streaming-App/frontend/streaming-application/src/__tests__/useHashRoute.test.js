import { afterEach, describe, expect, it } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { useHashRoute } from "../lib/useHashRoute";

afterEach(() => {
  window.location.hash = "";
});

describe("useHashRoute", () => {
  it("parses a route with no param", () => {
    window.location.hash = "#/incidents";
    const { result } = renderHook(() => useHashRoute());

    const [route, , param] = result.current;
    expect(route).toBe("incidents");
    expect(param).toBeNull();
  });

  it("parses a route carrying a deep-link param after it", () => {
    window.location.hash = "#/pull-requests/07451c80-2502-4a83-8fcb-ba849c261d6c";
    const { result } = renderHook(() => useHashRoute());

    const [route, , param] = result.current;
    expect(route).toBe("pull-requests");
    expect(param).toBe("07451c80-2502-4a83-8fcb-ba849c261d6c");
  });

  it("navigate(route, param) sets a hash the hook itself parses back out", async () => {
    const { result } = renderHook(() => useHashRoute());

    act(() => {
      const [, navigate] = result.current;
      navigate("incidents", "incident-42");
    });

    // jsdom dispatches `hashchange` asynchronously relative to the
    // `location.hash =` assignment, so the state update lands a tick later.
    await waitFor(() => expect(result.current[0]).toBe("incidents"));
    expect(result.current[2]).toBe("incident-42");
  });

  it("navigate(route) with no param omits the extra hash segment", () => {
    const { result } = renderHook(() => useHashRoute());

    act(() => {
      const [, navigate] = result.current;
      navigate("uploads");
    });

    expect(window.location.hash).toBe("#/uploads");
  });

  it("falls back to library for an unknown route, param and all", () => {
    window.location.hash = "#/not-a-real-route/whatever";
    const { result } = renderHook(() => useHashRoute());

    const [route] = result.current;
    expect(route).toBe("library");
  });
});
