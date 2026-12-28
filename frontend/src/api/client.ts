const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api/v1';

const TOKEN_KEY = 'hireiq_access_token';

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (options.body && !(options.body instanceof FormData) && !(options.body instanceof Blob) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  });

  if (!res.ok) {
    let detail = res.status >= 500
      ? `Server error (HTTP ${res.status}). Check that the FastAPI backend is running on port 8000.`
      : `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // keep friendly status message
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export async function uploadAudioWithRetry(
  token: string,
  questionId: string,
  blob: Blob,
  maxAttempts = 3,
  onRetry?: (attempt: number) => void,
): Promise<{ response_id: string; task_id: string; status: string }> {
  let lastError: unknown;
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const form = new FormData();
      const ext = blob.type.includes('ogg') ? 'ogg' : blob.type.includes('wav') ? 'wav' : 'webm';
      form.append('file', blob, `answer.${ext}`);
      return await apiRequest<{ response_id: string; task_id: string; status: string }>(
        `/public/sessions/${encodeURIComponent(token)}/answers/${encodeURIComponent(questionId)}`,
        { method: 'POST', body: form },
      );
    } catch (err) {
      lastError = err;
      if (attempt < maxAttempts) {
        onRetry?.(attempt);
        await new Promise((r) => setTimeout(r, 700 * attempt));
      }
    }
  }
  throw lastError instanceof Error ? lastError : new Error('Audio upload failed after retries');
}

export async function downloadReportPdf(sessionId: string, candidateName: string): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(`${API_BASE}/sessions/${encodeURIComponent(sessionId)}/report`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    credentials: 'include',
  });
  if (!res.ok) {
    throw new ApiError(res.status, `Failed to download PDF (HTTP ${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `hireiq_${candidateName.toLowerCase().replace(/\s+/g, '_')}.pdf`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
