export interface HttpErrorLike {
  status?: number;
  error?: { detail?: string; retry_after?: number };
  headers?: { get?: (name: string) => string | null };
}

export function extractRetryAfterSeconds(err: unknown): number | null {
  const httpErr = err as HttpErrorLike | null | undefined;
  const bodyRetry = httpErr?.error?.retry_after;
  if (typeof bodyRetry === 'number' && Number.isFinite(bodyRetry) && bodyRetry > 0) {
    return Math.ceil(bodyRetry);
  }
  const headerRaw = httpErr?.headers?.get?.('Retry-After');
  if (headerRaw) {
    const parsed = Number(headerRaw);
    if (Number.isFinite(parsed) && parsed > 0) {
      return Math.ceil(parsed);
    }
  }
  return null;
}

export function formatRateLimitMessage(err: unknown, actionHint?: string): string {
  const retryAfter = extractRetryAfterSeconds(err);
  if (retryAfter !== null) {
    return `Límite de solicitudes alcanzado (429). Reintenta en ${retryAfter} s.`;
  }
  return actionHint
    ? `Límite de solicitudes alcanzado (429). ${actionHint}`
    : 'Límite de solicitudes alcanzado (429). Espera unos segundos antes de reintentar.';
}

export function formatUnavailableMessage(subject = 'El servicio de datos'): string {
  return `${subject} no está disponible temporalmente (503). Inténtalo más tarde.`;
}
