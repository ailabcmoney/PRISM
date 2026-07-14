import { useEffect, useMemo, useRef, useState } from "react";
import type { Clip, Segment } from "../../types";
import { clipsOf, findSession, EFFECTS, FILTERS } from "../../mock";

const TICK_MS = 80;
const TICK_SEC = 0.08;

export function useEditorState(sessionId: string, initialClipId: string) {
  const session = findSession(sessionId);
  // Editable local copy of this session's candidate clips. No API — edits stay in memory.
  const [clips, setClips] = useState<Clip[]>(() =>
    clipsOf(sessionId).map((c) => ({ ...c, segments: c.segments.map((s) => ({ ...s })) })),
  );
  const [clipId, setClipId] = useState(initialClipId);
  const [selId, setSelId] = useState<string>(
    () => clipsOf(sessionId).find((c) => c.id === initialClipId)?.segments[0]?.id ?? "",
  );
  const [playing, setPlaying] = useState(false);
  const [playhead, setPlayhead] = useState(0);

  // `clip` is undefined when the url points at an unknown session/clip — EditorPage renders a
  // not-found state in that case, so everything below must tolerate the empty shape.
  const clip = clips.find((c) => c.id === clipId) ?? clips[0];
  const segs = clip?.segments ?? [];
  const total = useMemo(() => segs.reduce((a, s) => a + s.dur, 0) || 1, [segs]);
  const segIndex = Math.max(0, segs.findIndex((s) => s.id === selId));
  const seg = segs[segIndex] ?? segs[0];

  // Playback: advance the playhead, and select whichever segment it is sweeping over.
  const totalRef = useRef(total);
  totalRef.current = total;
  const segsRef = useRef(segs);
  segsRef.current = segs;

  useEffect(() => {
    if (!playing) return;
    const iv = setInterval(() => {
      setPlayhead((prev) => {
        let ph = prev + TICK_SEC;
        if (ph >= totalRef.current) ph = 0;
        let acc = 0;
        for (const s of segsRef.current) {
          if (ph >= acc && ph < acc + s.dur) {
            setSelId(s.id);
            break;
          }
          acc += s.dur;
        }
        return ph;
      });
    }, TICK_MS);
    return () => clearInterval(iv);
  }, [playing]);

  function selectClip(nextId: string) {
    const next = clips.find((c) => c.id === nextId);
    if (!next) return;
    setClipId(nextId);
    setSelId(next.segments[0].id);
    setPlayhead(0);
  }

  function patchSeg(patch: Partial<Segment>) {
    setClips((prev) =>
      prev.map((c) =>
        c.id !== clipId
          ? c
          : { ...c, segments: c.segments.map((s) => (s.id === selId ? { ...s, ...patch } : s)) },
      ),
    );
  }

  function deleteSeg() {
    if (segs.length <= 1) return;
    const remaining = segs.filter((s) => s.id !== selId);
    setClips((prev) =>
      prev.map((c) =>
        c.id !== clipId ? c : { ...c, segments: c.segments.filter((s) => s.id !== selId) },
      ),
    );
    // Select the segment before the deleted one; deleting the first one selects the new first.
    setSelId(remaining[Math.max(0, segIndex - 1)].id);
    setPlayhead(0);
  }

  /** Reassign every segment's effect and filter in the current clip. */
  function reroll() {
    const off = Math.floor(performance.now()) % 7;
    setClips((prev) =>
      prev.map((c) =>
        c.id !== clipId
          ? c
          : {
              ...c,
              segments: c.segments.map((s, i) => ({
                ...s,
                effect: EFFECTS[(i * 3 + off) % EFFECTS.length],
                filter: FILTERS[(i * 4 + off) % FILTERS.length],
              })),
            },
      ),
    );
  }

  return {
    session,
    clips,
    clip,
    seg,
    segIndex,
    total,
    playing,
    playhead,
    selectClip,
    selectSeg: setSelId,
    togglePlay: () => setPlaying((p) => !p),
    patchSeg,
    deleteSeg,
    reroll,
  };
}
