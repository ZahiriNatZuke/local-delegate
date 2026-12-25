// The only place that talks to the network. Everything else asks through a resource module.

/** Longest wait for one answer. A request that hangs must not freeze its poll for ever. */
export const REQUEST_TIMEOUT_MS = 30_000;

export class ApiError extends Error {
  readonly path: string;
  /** HTTP status, or 0 when nobody answered. */
  readonly status: number;
  constructor(path: string, status: number) {
    super(`${path}: ${status || "no answer"}`);
    this.name = "ApiError";
    this.path = path;
    this.status = status;
  }
}

export async function request<T>(path: string, query = "", signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS);
  let response: Response;
  try {
    response = await fetch(query ? `${path}?${query}` : path, {
      headers: { Accept: "application/json" },
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(path, 0);
  }
  if (!response.ok) throw new ApiError(path, response.status);
  try {
    return (await response.json()) as T;
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(path, response.status);
  }
}
