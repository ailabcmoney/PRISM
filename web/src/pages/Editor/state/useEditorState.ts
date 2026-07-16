import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Clip, Selection, Session, TextStyle, TrackKind } from "../../../types";
import { getJSON, putJSON } from "../../../lib/api";
import { editorReducer, type EditorAction } from "./editorReducer";
import { canRedo, canUndo, createHistory, pushHistory, redo, undo, type History } from "./history";
import { totalDur } from "./derive";
import type { TabId } from "../inspector/InspectorPanel";

const TICK_MS = 80;
const TICK_SEC = 0.08;

/** All candidate clips of one session, edited in memory. History holds the whole set. */
type EditorData = { clips: Clip[] };

export function useEditorState(sessionId: string, initialClipId: string) {
  const [session, setSession] = useState<Session | undefined>(undefined);
  const [history, setHistory] = useState<History<EditorData>>(() => createHistory({ clips: [] }));
  const [loading, setLoading] = useState(true);
  // 每支 clip 上次落地（PUT 成功或初始載入）的 JSON 快照 —— dirty 判斷的基準。
  const savedRef = useRef<Record<string, string>>({});

  // Load this session's candidate clips + metadata from the API, then seed the history. The
  // reducer/history/playback below is unchanged — only the seed source moved from mock to fetch.
  useEffect(() => {
    let alive = true;
    setLoading(true);
    Promise.all([
      getJSON<Clip[]>(`/api/sessions/${sessionId}/clips`),
      getJSON<Session>(`/api/sessions/${sessionId}`),
    ])
      .then(([clips, ses]) => {
        if (!alive) return;
        setHistory(createHistory({ clips: clips.map((c) => structuredClone(c)) }));
        savedRef.current = Object.fromEntries(clips.map((c) => [c.id, JSON.stringify(c)]));
        setSession(ses);
        setLoading(false);
      })
      .catch(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [sessionId]);

  const [clipId, setClipId] = useState(initialClipId);
  const [selection, setSelection] = useState<Selection[]>([]);
  const [playing, setPlaying] = useState(false);
  const [playhead, setPlayhead] = useState(0);
  // Right-rail active tab — lifted here (rather than local state in InspectorPanel) so selection
  // entry points elsewhere (timeline, preview) can route it based on where the selection came
  // from, not just the selected item's kind. See EditorPage's onSelect wrappers.
  const [inspectorTab, setInspectorTab] = useState<TabId>("text");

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

  // dirty 才 PUT：30s 自動存與播放/放大前置存檔共用。回傳是否成功（無需存也算成功）。
  const saveClip = useCallback(async (): Promise<boolean> => {
    const cur = history.present.clips.find((c) => c.id === clipId);
    if (!cur) return false;
    const json = JSON.stringify(cur);
    if (savedRef.current[cur.id] === json) return true;
    try {
      await putJSON(`/api/clips/${cur.id}`, cur);
      savedRef.current[cur.id] = json;
      return true;
    } catch (e) {
      console.error("自動存檔失敗", e);
      return false;
    }
  }, [history, clipId]);

  const saveRef = useRef(saveClip);
  saveRef.current = saveClip;
  useEffect(() => {
    const iv = setInterval(() => void saveRef.current(), 30_000);
    return () => clearInterval(iv);
  }, []);

  // AI 重新編輯的結果：整支替換、一步進 undo 歷史（Cmd+Z 可復原）。
  // 不動 savedRef —— 讓 30s 自動存/播放前存檔把它 PUT 上去。
  const applyClip = useCallback(
    (next: Clip) => dispatch({ type: "replaceClip", clip: next }),
    [dispatch],
  );

  // 切角生成完成後重撈：既有 clip 保留現值（不丟未存編輯），只 append 新 id。
  const refreshClips = useCallback(async () => {
    const fresh = await getJSON<Clip[]>(`/api/sessions/${sessionId}/clips`);
    for (const c of fresh) {
      if (!(c.id in savedRef.current)) savedRef.current[c.id] = JSON.stringify(c);
    }
    setHistory((h) => {
      const have = new Set(h.present.clips.map((c) => c.id));
      const added = fresh.filter((c) => !have.has(c.id)).map((c) => structuredClone(c));
      if (!added.length) return h;
      return pushHistory(h, { clips: [...h.present.clips, ...added] });
    });
  }, [sessionId]);

  // `jumpToSec`, when given, moves the playhead to that time in the same call — used by every
  // selection entry point that should also seek (timeline blocks, transcript rows), so the
  // playhead always follows what the user just selected. Plain multi-select (marquee, additive
  // clicks) omits it and leaves the playhead untouched.
  const select = useCallback((sel: Selection[], additive = false, jumpToSec?: number) => {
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
    if (jumpToSec !== undefined) setPlayhead(jumpToSec);
  }, []);

  const selectClip = useCallback((id: string) => {
    setClipId(id);
    setSelection([]);
    setPlayhead(0);
  }, []);

  // Adds an item of `kind` (creating a same-kind track first if the clip has none) and selects
  // it, so the caller can jump straight into editing the new block (樣式 tab's "新增文字", or a
  // sticker/vfx/filter dropped straight onto the preview). addItem doesn't report the id it
  // created — reducers stay pure and dispatch returns void — so we run it here against the
  // current clip to diff the track's item ids before/after.
  const addAssetItem = useCallback(
    (
      kind: TrackKind,
      assetId: string,
      start: number,
      opts?: { text?: string; x?: number; y?: number; style?: Partial<TextStyle> },
    ) => {
      const cur = clips.find((c) => c.id === clipId);
      if (!cur) return;

      let working = cur;
      let trackId = working.tracks.find((t) => t.kind === kind)?.id;
      if (!trackId) {
        working = editorReducer(working, { type: "addTrack", kind });
        trackId = working.tracks.find((t) => t.kind === kind)!.id;
      }

      const beforeIds = new Set(working.tracks.find((t) => t.id === trackId)?.items.map((i) => i.id) ?? []);
      const nextClip = editorReducer(working, {
        type: "addItem",
        trackId,
        assetId,
        start,
        text: opts?.text,
        x: opts?.x,
        y: opts?.y,
        style: opts?.style,
      });
      const added = nextClip.tracks.find((t) => t.id === trackId)?.items.find((i) => !beforeIds.has(i.id));
      // The track may have no free gap left (editorReducer's addItem returns the clip unchanged
      // in that case) — skip the history push so undo doesn't leave a no-op step.
      if (!added) return;

      setHistory((h) => {
        const clipsNext = h.present.clips.map((c) => (c.id === clipId ? nextClip : c));
        return pushHistory(h, { clips: clipsNext });
      });
      setSelection([{ trackId, itemId: added.id }]);
      // Follow the newly added block: `added.start` is the reducer's actual (gap-clamped)
      // position, which may differ slightly from the requested `start`.
      setPlayhead(added.start);
    },
    [clips, clipId],
  );

  const addTextItem = useCallback(
    (text: string, start: number, style?: Partial<TextStyle>) => addAssetItem("text", "", start, { text, style }),
    [addAssetItem],
  );

  return {
    session,
    loading,
    clips,
    clip,
    total,
    playing,
    playhead,
    selection,
    inspectorTab,
    setInspectorTab,
    canUndo: canUndo(history),
    canRedo: canRedo(history),
    selectClip,
    saveClip,
    applyClip,
    refreshClips,
    setPlayhead,
    togglePlay: () => setPlaying((p) => !p),
    pause: () => setPlaying(false),
    select,
    clearSelection: () => setSelection([]),
    dispatch,
    addTextItem,
    addAssetItem,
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
