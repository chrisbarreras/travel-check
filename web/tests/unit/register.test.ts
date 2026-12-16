// The offline copy never competes with the first view (specs/009 FR-005).
import { afterEach, expect, it, vi } from "vitest";
import { registerWorker } from "../../src/app/register";
import { SAVE_MESSAGE } from "../../src/sw/worker";

afterEach(() => {
  Reflect.deleteProperty(navigator, "serviceWorker");
});

function stub() {
  const postMessage = vi.fn();
  const register = vi.fn(() => Promise.resolve());
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: { register, ready: Promise.resolve({ active: { postMessage } }) },
  });
  return { register, postMessage };
}

it("registers only once the page has loaded, then asks for a missing copy", async () => {
  const { register, postMessage } = stub();
  const state = vi.spyOn(document, "readyState", "get").mockReturnValue("interactive");
  registerWorker("/base/");
  expect(register).not.toHaveBeenCalled();
  state.mockReturnValue("complete");
  window.dispatchEvent(new Event("load"));
  expect(register).toHaveBeenCalledExactlyOnceWith("/base/sw.js");
  await vi.waitFor(() => {
    expect(postMessage).toHaveBeenCalledExactlyOnceWith(SAVE_MESSAGE);
  });
});

it("registers at once on a page that has already loaded", () => {
  const { register } = stub();
  vi.spyOn(document, "readyState", "get").mockReturnValue("complete");
  registerWorker("/");
  expect(register).toHaveBeenCalledOnce();
});
