import { begin } from "./pending";
import { ApiError } from "@zeroone-delivery/api-client";

export async function createAndSelect(
  identity: { csrf?: string; username: string; name: string },
  create: (requestId: string) => Promise<{ id: string }>,
  select: (id: string) => Promise<void>,
) {
  const { csrf, username, name } = identity;
  const attempt = await begin("team", [csrf, username, name]);
  let created = attempt.step;
  if (!created || !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/.test(created)) {
    try {
      created = (await create(attempt.requestId)).id;
      attempt.mark(created);
    } catch (error) {
      if (error instanceof ApiError && [403, 404, 409, 422].includes(error.status)) attempt.finish();
      throw error;
    }
  }
  try {
    await select(created);
  } catch (error) {
    // A version conflict is retryable. A removed workspace must not trap the name.
    if (error instanceof ApiError && error.status === 404) attempt.finish();
    throw error;
  }
  attempt.finish();
}
