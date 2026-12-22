// A consumer supplies its own openapi-typescript paths.
type Method = "get" | "post" | "patch" | "put" | "delete";
type Routes<Paths, M extends Method> = {
  [P in keyof Paths]: Paths[P] extends Record<M, { responses: unknown }> ? P : never;
}[keyof Paths] &
  string;
type Body<Op> = Op extends { requestBody: { content: { "application/json": infer T } } }
  ? [body: T]
  : Op extends { requestBody: { content: { "application/octet-stream": unknown } } }
    ? [body: Blob, uploadId: string]
    : [];
type Options<Op> = { csrf?: string; signal?: AbortSignal } & (Op extends {
  parameters: { query: infer Q };
}
  ? { query: Q }
  : Op extends { parameters: { query?: infer Q } }
    ? { query?: Q }
    : { query?: never });
type ResponseData<R> = R extends { content: { "application/json": infer T } }
  ? T
  : R extends { content: { "application/octet-stream": unknown } }
    ? Blob
    : undefined;
type Output<Op> = Op extends { responses: infer R }
  ? ResponseData<R[keyof R & (200 | 201 | 202 | 204)]>
  : never;

export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly status = 0,
    readonly retryAfter?: number,
    readonly requestId?: string,
  ) {
    super(code);
  }
}

async function failure(response: Response) {
  const payload: unknown = await response.json().catch(() => null);
  const error: unknown =
    payload && typeof payload === "object" && "error" in payload ? payload.error : null;
  const detail = error && typeof error === "object" ? error : {};
  const code = "code" in detail && typeof detail.code === "string" ? detail.code : "server.error";
  const id = response.headers.get("X-Request-Id") ?? undefined;
  const delay = response.headers.get("Retry-After");
  const retry =
    response.status === 429 && delay && /^\d+$/.test(delay) && Number.isSafeInteger(Number(delay))
      ? Number(delay)
      : undefined;
  return new ApiError(code, response.status, retry, id);
}

type ObserveSession = () => ((error: ApiError) => void) | undefined;

export function createClient<Paths>(
  fetcher: typeof fetch = fetch,
  observe?: ObserveSession,
  apiOrigin = "",
) {
  if (apiOrigin && (!apiOrigin.startsWith("https://") || new URL(apiOrigin).origin !== apiOrigin))
    throw new ApiError("request.invalid");
  return transport<Paths>(fetcher, observe, undefined, apiOrigin);
}

export function createBearerClient<Paths>(token: string, fetcher: typeof fetch = fetch) {
  if (!/^[A-Za-z0-9._~-]+$/.test(token)) throw new ApiError("request.invalid");
  return transport<Pick<Paths, Extract<keyof Paths, `/api/v1/${string}`>>>(fetcher, undefined, token);
}

function transport<Paths>(fetcher: typeof fetch, observe?: ObserveSession, token?: string, origin = "") {
  return async function request<M extends Method, P extends Routes<Paths, M>>(
    method: M,
    path: P,
    options: Options<Paths[P][M & keyof Paths[P]]>,
    ...args: Body<Paths[P][M & keyof Paths[P]]>
  ): Promise<Output<Paths[P][M & keyof Paths[P]]>> {
    if (!path.startsWith("/") || path.startsWith("//") || path.includes("\\"))
      throw new ApiError("request.invalid");
    const headers = new Headers({ Accept: "application/json" });
    const onError = observe?.();
    if (token) {
      if (!/^\/api\/v1\/[a-zA-Z0-9_/-]+$/.test(path) || options.csrf)
        throw new ApiError("request.invalid");
      headers.set("Authorization", "Bearer " + token);
    } else if (method !== "get") {
      if (!options.csrf) throw new ApiError("auth.csrf");
      headers.set("X-CSRF-Token", options.csrf);
    }
    const binary = args.length === 2;
    if (binary) {
      headers.set("X-Upload-Id", args[1]);
      headers.set("Content-Type", "application/octet-stream");
    } else if (args.length) headers.set("Content-Type", "application/json");
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(options.query ?? {})) {
      if (value != null) query.set(key, String(value));
    }
    const url = origin + path + (query.size ? "?" + query.toString() : "");
    const response = await fetcher(url, {
      method: method.toUpperCase(),
      headers,
      body: binary ? args[0] : JSON.stringify(args[0]),
      signal: options.signal,
      cache: "no-store",
      credentials: token ? "omit" : origin ? "include" : "same-origin",
      mode: origin ? "cors" : "same-origin",
      redirect: "error",
    }).catch((error: unknown) => {
      if (options.signal?.aborted) throw error;
      throw new ApiError("network");
    });
    if (!response.ok) {
      const problem = await failure(response);
      if (!options.signal?.aborted) onError?.(problem);
      throw problem;
    }
    if (response.status === 204) return undefined as Output<Paths[P][M & keyof Paths[P]]>;
    if (
      ["application/octet-stream", "image/jpeg", "image/png"].includes(
        response.headers.get("Content-Type")?.split(";")[0] ?? "",
      )
    )
      return (await response.blob()) as Output<Paths[P][M & keyof Paths[P]]>;
    return response.json().catch(() => {
      throw new ApiError("server.error", response.status);
    });
  };
}
