import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Clip, Selection } from "../../../types";
import { clipsOf, findSession } from "../../../mock";
import { editorReducer, type EditorAction } from "./editorReducer";
import { canRedo, canUndo, createHistory, pushHistory, redo, undo, type History } from "./history";
import { totalDur } from "./derive";

const TICK_MS = 80;
const TICK_SEC = 0.08;

/** All candidate clips of one session, edited in memory. History holds the whole set. */
type EditorData = { clips: Clip[] };

export function useEditorState(sessionId: string, initialClipId: string) {
  const session = findSession(sessionId);
  const [history, setHistory] = useState<History<EditorData>>(() =>
    createHistory({
      clips: clipsOf(sessionId).map((c) => structuredClone(c)),
    }),
  );
  const [clipId, setClipId] = useState(initialClipId);
  const [selection, setSelection] = useState<Selection[]>([]);
  const [playing, setPlaying] = useState(false);
  const [playhead, setPlayhead] = useState(0);

  const clips = history.present.clips;
  const clip = clips.find((c) => c.id === clipId) ?? clips[0];
  const total = useMemo(() => (clip ? totalDur(clip) : 0), [clip]);

  const totalRef = useRef(total);
  totalRef.current = total;

  useEffect(() => {
    if (!playing) return;
    const iv = setInterval(() => {
      setPlayhead((prev) => {
        const next = prev + TICK_SEC;
        return next >= totalRef.current ? 0 : next;
      });
    }, TICK_MS);
    return () => clearInterval(iv);
  }, [playing]);

  const dispatch = useCallback(
    (action: EditorAction) => {
      setHistory((h) => {
        const cur = h.present.clips.find((c) => c.id === clipId);
        if (!cur) return h;
        const nextClip = editorReducer(cur, action);
        if (nextClip === cur) return h;
        const clipsNext = h.present.clips.map((c) => (c.id === clipId ? nextClip : c));
        return pushHistory(h, { clips: clipsNext });
      });
    },
    [clipId],
  );

  const select = useCallback((sel: Selection[], additive = false) => {
    setSelection((prev) => {
      if (!additive) return sel;
      const merged = [...prev];
      for (const s of sel) {
        const at = merged.findIndex((m) => m.trackId === s.trackId && m.itemId === s.itemId);
        if (at >= 0) merged.splice(at, 1);
        else merged.push(s);
      }
      return merged;
    });
  }, []);

  const selectClip = useCallback((id: string) => {
    setClipId(id);
    setSelection([]);
    setPlayhead(0);
  }, []);

  return {
    session,
    clips,
    clip,
    total,
    playing,
    playhead,
    selection,
    canUndo: canUndo(history),
    canRedo: canRedo(history),
    selectClip,
    setPlayhead,
    togglePlay: () => setPlaying((p) => !p),
    select,
    clearSelection: () => setSelection([]),
    dispatch,
    undo: () => {
      setHistory((h) => undo(h));
      setSelection([]);
    },
    redo: () => {
      setHistory((h) => redo(h));
      setSelection([]);
    },
  };
}
