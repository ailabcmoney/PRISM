async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* 非 JSON 錯誤，用 statusText */
    }
    throw new Error(`${res.status} ${detail}`);
  }
  return res.json() as Promise<T>;
}

export const getJSON = <T>(path: string) => req<T>(path);
export const putJSON = <T>(path: string, body: unknown) =>
  req<T>(path, { method: "PUT", body: JSON.stringify(body) });
export const postJSON = <T>(path: string, body?: unknown) =>
  req<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const videoUrl = (clipId: string) => `/api/clips/${clipId}/video`;

export const sourceUrl = (sessionId: string) => `/api/sessions/${sessionId}/source`;

export const posterUrl = (sessionId: string) => `/api/sessions/${sessionId}/poster`;

export const clipPosterUrl = (clipId: string) => `/api/clips/${clipId}/poster`;

export const avatarUrl = (streamerId: string) => `/api/streamers/${streamerId}/avatar`;
