import type { components } from './schema';

type ValidationError = components['schemas']['ValidationError'];

/** Thrown by query/mutation functions so TanStack Query surfaces a readable message. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/**
 * FastAPI returns `{detail: string}` for errors we raise and `{detail: ValidationError[]}`
 * for request validation (422). Turn either into one human-readable line.
 */
export function toApiError(status: number, body: unknown): ApiError {
  const detail = (body as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === 'string') return new ApiError(status, detail);
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as ValidationError;
    const field = first.loc.filter((p) => p !== 'body').join('.');
    return new ApiError(status, field ? `${field}: ${first.msg}` : first.msg);
  }
  return new ApiError(status, `Request failed (${status})`);
}
