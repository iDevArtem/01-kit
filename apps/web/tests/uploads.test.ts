import { afterEach, expect, it, vi } from "vitest";
import { upload } from "@/lib/uploads";

const request = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ request }));

afterEach(() => {
  vi.unstubAllGlobals();
  request.mockReset();
});

it("sends only signed form fields and the file to S3", async () => {
  const direct = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", direct);
  const file = new File(["abc"], "report.txt", { type: "text/plain" });
  request
    .mockResolvedValueOnce({
      uploadId: "1",
      direct: { url: "https://s3.invalid/", fields: { key: "private/temporary" } },
    })
    .mockResolvedValueOnce({ id: "v" });
  const result = await upload(file, { workspaceId: "workspace", avatar: false }, { csrf: "private" });
  expect(result.id).toBe("v");
  expect(request.mock.calls[0][3].sha256).toBe(
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
  );
  const [url, init] = direct.mock.calls[0];
  expect(url).toBe("https://s3.invalid/");
  expect(init).toMatchObject({ credentials: "omit", redirect: "error", referrerPolicy: "no-referrer" });
  expect(init.headers).toBeUndefined();
  expect([...init.body.keys()]).toEqual(["key", "file"]);
  expect(request.mock.calls.map((args) => args[1])).toEqual(["/api/uploads", "/api/uploads/complete"]);
});

it("cancels the original reservation after a failed transfer", async () => {
  request
    .mockResolvedValueOnce({ uploadId: "1", direct: null })
    .mockRejectedValueOnce(new Error("transfer"))
    .mockResolvedValueOnce(undefined);
  await expect(
    upload(
      new File(["abc"], "report.txt", { type: "text/plain" }),
      { workspaceId: "home", avatar: false },
      { csrf: "proof" },
    ),
  ).rejects.toThrow("transfer");
  expect(request.mock.calls[2]).toEqual([
    "post",
    "/api/uploads/cancel",
    { csrf: "proof" },
    { uploadId: "1" },
  ]);
});

it("reuses the request and bytes when checking outlives the lost response", async () => {
  const { ApiError } = await import("@zeroone-delivery/api-client");
  const file = new File(["queued"], "a.txt", { type: "text/plain" });
  const send = () => upload(file, { workspaceId: "space", avatar: false }, { csrf: "user" });
  request.mockResolvedValueOnce({uploadId: "t"})
    .mockResolvedValueOnce(undefined)
    .mockRejectedValueOnce(new ApiError("network"))
    .mockResolvedValueOnce({uploadId:"t", checking:true})
    .mockResolvedValueOnce({uploadId:"t", confirmed:true})
    .mockResolvedValueOnce({id:"v"});
  await expect(send()).rejects.toMatchObject({code:"file.checking"});
  await expect(send()).resolves.toEqual({id:"v"});
  const ids = request.mock.calls.filter(call => call[1]==="/api/uploads").map(call=>call[3].requestId);
  expect(new Set(ids).size).toBe(1);
  expect(request.mock.calls.filter(call => call[0]==="put")).toHaveLength(1);
  expect(request.mock.calls.some(call => call[1].endsWith("cancel"))).toBe(false);
  request.mockResolvedValueOnce({uploadId:"new",confirmed:true}).mockResolvedValueOnce({id:"new"});
  await send();
  expect(request.mock.calls[6][3].requestId).not.toBe(ids[0]);
});

it("keeps the same confirmed request when the server limits the result lookup", async () => {
  const { ApiError } = await import("@zeroone-delivery/api-client");
  const file = new File(["known"], "b.txt", { type: "text/plain" });
  const send = () => upload(file, { workspaceId: "space", avatar: false }, { csrf: "user" });
  request.mockResolvedValueOnce({ uploadId: "t", confirmed: true })
    .mockRejectedValueOnce(new ApiError("rate.limited", 429))
    .mockResolvedValueOnce({ uploadId: "t", confirmed: true })
    .mockResolvedValueOnce({ id: "v" });
  await expect(send()).rejects.toMatchObject({ status: 429 });
  await expect(send()).resolves.toEqual({ id: "v" });
  expect(request.mock.calls[2][3].requestId).toBe(request.mock.calls[0][3].requestId);
});
