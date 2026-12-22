import { afterEach, expect, it, vi } from "vitest";

afterEach(() => vi.unstubAllGlobals());

it("keeps the created team through a revision conflict but releases a removed target", async () => {
  const { createAndSelect } = await import("@/lib/team");
  const { ApiError } = await import("@zeroone-delivery/api-client");
  const input = { name: "Retry", username: "anna", csrf: "session" };
  const create = vi.fn(async () => ({ id: crypto.randomUUID() }));
  const select = vi.fn()
    .mockRejectedValueOnce(new ApiError("access.conflict", 409))
    .mockRejectedValueOnce(new ApiError("access.missing", 404))
    .mockResolvedValueOnce(undefined);
  await expect(createAndSelect(input, create, select)).rejects.toMatchObject({status:409});
  await expect(createAndSelect(input, create, select)).rejects.toMatchObject({status:404});
  await createAndSelect(input, create, select);
  expect(create).toHaveBeenCalledTimes(2);
  expect(select.mock.calls[0]).toEqual(select.mock.calls[1]);
  expect(select.mock.calls[2]).not.toEqual(select.mock.calls[0]);
});

it("resumes lost create and select responses across reloads, isolated by session and input", async () => {
  const cache = new Map<string,string>();
  vi.stubGlobal("sessionStorage", {
    setItem: (key: string, value: string) => cache.set(key, value),
    getItem: (key: string) => cache.get(key),
    removeItem: (key: string) => cache.delete(key),
  });
  const team = { csrf: "private-proof", username: "alice", name: "Studio" };
  const id = crypto.randomUUID();
  const create = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValue({id});
  const select = vi.fn().mockRejectedValueOnce(new Error("selection")).mockResolvedValue(undefined);
  async function reload(input = team) {
    vi.resetModules();
    const { createAndSelect } = await import("@/lib/team");
    return createAndSelect(input, create, select);
  }
  await expect(reload()).rejects.toThrow("lost");
  await expect(reload()).rejects.toThrow("selection");
  expect(create.mock.calls[0][0]).toBe(create.mock.calls[1][0]);
  expect(JSON.stringify([...cache])).not.toMatch(/Studio|alice|private-proof/);
  await reload({...team, csrf: "other-proof"});
  await reload({...team, name: "different"});
  expect(new Set(create.mock.calls.map(([key]) => key)).size).toBe(3);
  await reload();
  expect(create).toHaveBeenCalledTimes(4);
  expect(select).toHaveBeenLastCalledWith(id);
  expect(cache.size).toBe(0);
});

it("uses one request ID for a lost channel test and scopes it to the connection revision", async () => {
  const { testChannel } = await import("@/lib/pending");
  const ref = { csrf: "proof", workspaceId: "team", username: "alice", revision: 1 };
  const send = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue(undefined);
  await expect(testChannel(ref, send)).rejects.toThrow("offline");
  await testChannel({...ref, revision: 2}, send);
  await testChannel(ref, send);
  await testChannel(ref, send);
  const ids = send.mock.calls.map(([key]) => key);
  expect(ids[0]).toBe(ids[2]);
  expect(new Set(ids).size).toBe(3);
});
