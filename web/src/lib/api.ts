import type { Clip } from "../types";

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

export const getClipCopy = (clipId: string) =>
  getJSON<{ copy: string | null }>(`/api/clips/${clipId}/copy`);
export const generateClipCopy = (clipId: string, platforms: string[]) =>
  postJSON<{ copy: string }>(`/api/clips/${clipId}/copy`, { platforms });
export const saveClipCopy = (clipId: string, copy: string) =>
  putJSON<{ status: string }>(`/api/clips/${clipId}/copy`, { copy });

export const avatarUrl = (streamerId: string) => `/api/streamers/${streamerId}/avatar`;

export type AiTemplateMeta = {
  id: string;
  name: string;
  tagline: string;
  angles: string[];
  thumb: string;
};

export type AngleSuggestion = {
  id: string;
  name: string;
  brief: string;
  style: string;
  templateId: string;
  templateName: string;
};

export const getAiTemplates = () => getJSON<AiTemplateMeta[]>("/api/ai-templates");

export const suggestAngles = (sessionId: string, exclude: string[]) =>
  postJSON<{ angles: AngleSuggestion[] }>(`/api/sessions/${sessionId}/angles/suggest`, { exclude });

export const generateAngle = (sessionId: string, a: AngleSuggestion) =>
  postJSON<{ jobId: string }>(`/api/sessions/${sessionId}/angles/generate`, {
    angle: { id: a.id, name: a.name, brief: a.brief, style: a.style, templateId: a.templateId },
  });

export const restyleClip = (clipId: string, templateId: string, clip: Clip) =>
  postJSON<{ clip: Clip; warnings: string[] }>(`/api/clips/${clipId}/restyle`, { templateId, clip });

export type ActiveAngleJob = {
  jobId: string;
  status: string;
  progress: number;
  detail: string;
  angle: AngleSuggestion;
};

export const activeAngles = (sessionId: string) =>
  getJSON<{ jobs: ActiveAngleJob[] }>(`/api/sessions/${sessionId}/angles/active`);
