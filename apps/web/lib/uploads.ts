import { ApiError } from "@zeroone-delivery/api-client";
import { apiOrigin, request, type Model } from "./api";
import { begin, digest } from "./pending";

const images = ["image/png", "image/jpeg", "image/webp"] as const;
const formats = [...images, "application/pdf", "text/plain"] as const;
export const imageAccept = images.join(",");
export const fileAccept = formats.join(",");

export function contentUrl(id: string, preview = false) {
  return apiOrigin + "/api/files/content?" + new URLSearchParams({ versionId: id, preview: String(preview) });
}

export async function upload(
  file: File,
  target: Pick<Model["UploadSpec"], "workspaceId" | "projectId" | "fileId" | "baseVersion" | "avatar">,
  opts: { csrf?: string },
  maxSize = 8 * 1024 * 1024,
) {
  const mime = formats.find((type) => type === file.type);
  if (!mime || !file.size || file.size > maxSize || (target.avatar && !mime.startsWith("image/")))
    throw new ApiError("file.invalid");
  const sha256 = await digest(await file.arrayBuffer());
  const identity = [
    opts.csrf,
    target.workspaceId,
    target.projectId,
    target.fileId,
    target.baseVersion,
    target.avatar ?? false,
    file.name,
    mime,
    sha256,
  ];
  const { requestId, step, mark, finish } = await begin("upload", identity);
  const spec = { ...target, name: file.name, size: file.size, mime, sha256, requestId };
  const reserve = () => request("post", "/api/uploads", opts, spec);
  let ticket: Model["Ticket"];
  try {
    ticket = await reserve();
  } catch (error) {
    if (error instanceof ApiError && [404, 409, 413, 422].includes(error.status)) finish();
    throw error;
  }
  if (ticket.checking) throw new ApiError("file.checking");
  const { uploadId, direct } = ticket;
  const complete = async () => {
    const version = await request("post", "/api/uploads/complete", opts, { uploadId });
    finish();
    return version;
  };
  let confirming = ticket.confirmed || step === "sent";
  try {
    if (!confirming) {
      if (direct) {
        const form = new FormData();
        for (const [key, value] of Object.entries(direct.fields)) form.append(key, value);
        form.append("file", file);
        const response = await fetch(direct.url, {
          method: "POST",
          body: form,
          credentials: "omit",
          redirect: "error",
          referrerPolicy: "no-referrer",
        }).catch(() => {
          throw new ApiError("network");
        });
        if (!response.ok) throw new ApiError("server.unavailable", response.status);
      } else {
        await request("put", "/api/uploads/data", opts, file, uploadId);
      }
    }
    confirming = true;
    mark("sent");
    return await complete();
  } catch (error) {
    if (confirming && error instanceof ApiError && error.status === 429) throw error;
    if (
      confirming &&
      error instanceof ApiError &&
      (error.status === 409 || error.status < 400 || error.status >= 500)
    ) {
      // A conflicting or lost confirmation may still commit. Never cancel it speculatively.
      const same = await reserve().catch((cause) => {
        if (cause instanceof ApiError && cause.status === 409) finish();
        throw cause;
      });
      if (same.checking) throw new ApiError("file.checking");
      if (same.confirmed && same.uploadId === uploadId) return complete();
      throw error;
    }
    if (!confirming) {
      await request("post", "/api/uploads/cancel", opts, { uploadId }).catch(() => undefined);
    }
    finish();
    throw error;
  }
}
