import { useEffect, useState } from "react";
import type { Clip, Session, Streamer } from "../types";
import { getJSON } from "../lib/api";

type State<T> = { data: T; loading: boolean; error: string | null };

function useFetch<T>(path: string | null, empty: T): State<T> {
  const [state, setState] = useState<State<T>>({ data: empty, loading: path !== null, error: null });
  useEffect(() => {
    if (path === null) {
      setState({ data: empty, loading: false, error: null });
      return;
    }
    let alive = true;
    setState({ data: empty, loading: true, error: null });
    getJSON<T>(path)
      .then((data) => alive && setState({ data, loading: false, error: null }))
      .catch((e) => alive && setState({ data: empty, loading: false, error: String(e) }));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path]);
  return state;
}

export const useStreamers = () => useFetch<Streamer[]>("/api/streamers", []);
export const useSessions = (streamerId: string | null) =>
  useFetch<Session[]>(streamerId ? `/api/streamers/${streamerId}/sessions` : null, []);
export const useClips = (sessionId: string | null) =>
  useFetch<Clip[]>(sessionId ? `/api/sessions/${sessionId}/clips` : null, []);
