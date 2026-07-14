import { useRef, useState } from "react";
import type { ReactNode, PointerEvent as ReactPointerEvent } from "react";
import type { Clip, Selection, StickerItem, TextItem, TextSpan, Track, VfxItem } from "../../types";
import { activeFilter, itemsAt } from "./state/derive";
import type { EditorAction } from "./state/editorReducer";
import { findFilter, findSticker, findTemplate, findVfx } from "../../mock";
import { AssetThumb } from "../../components/AssetThumb";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./Preview.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  playing: boolean;
  onTogglePlay: () => void;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  dispatch: (a: EditorAction) => void;
};

type Dragging = { trackId: string; itemId: string; kind: "text" | "sticker" };

const clampPct = (v: number) => Math.min(100, Math.max(0, v));

/**
 * Split `text` into colored <span>s per `spans` (character index ranges) — the 重點字
 * (highlight) feature. Spans may arrive unsorted or reference ranges past the string end
 * (stale edits after the text itself changed), so every bound is clamped defensively.
 */
function renderSpans(text: string, spans: TextSpan[]): ReactNode {
  const sorted = [...spans].sort((a, b) => a.start - b.start);
  const nodes: ReactNode[] = [];
  let cursor = 0;
  sorted.forEach((s, i) => {
    const start = Math.max(cursor, Math.min(s.start, text.length));
    const end = Math.max(start, Math.min(s.start + s.length, text.length));
    if (start > cursor) nodes.push(<span key={`t${i}`}>{text.slice(cursor, start)}</span>);
    if (end > start) {
      nodes.push(
        <span key={`s${i}`} style={{ color: s.color }}>
          {text.slice(start, end)}
        </span>,
      );
    }
    cursor = end;
  });
  if (cursor < text.length) nodes.push(<span key="tail">{text.slice(cursor)}</span>);
  return nodes;
}

/**
 * 9:16 preview composed from the track model: filter, text, sticker and vfx overlays for the
 * current playhead, plus direct drag-to-position for text/sticker blocks.
 *
 * The filter is applied only to <VideoPlaceholder> (the striped surface); every overlay (badge,
 * text, stickers, vfx tags, ...) lives in the sibling `.overlays` layer so CSS `filter` never
 * reaches it — otherwise picking a filter like "負片衝擊" (invert) would flip overlay text
 * colors too, or "黑白高反差" (grayscale) would desaturate colored captions.
 */
export function Preview({ clip, total, playhead, playing, onTogglePlay, selection, onSelect, dispatch }: Props) {
  const frameRef = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<Dragging | null>(null);

  const filterItem = activeFilter(clip, playhead);
  const filter = filterItem ? findFilter(filterItem.filterId) : undefined;

  const hits = itemsAt(clip, playhead);
  const textHits = hits.filter((h): h is { track: Track; item: TextItem } => h.item.kind === "text");
  const stickerHits = hits.filter((h): h is { track: Track; item: StickerItem } => h.item.kind === "sticker");
  const vfxHits = hits.filter((h): h is { track: Track; item: VfxItem } => h.item.kind === "vfx");

  const isSelected = (trackId: string, itemId: string) =>
    selection.some((s) => s.trackId === trackId && s.itemId === itemId);

  const showCover = clip.coverAt !== null && Math.abs(playhead - clip.coverAt) <= 0.1;

  function startDrag(
    ev: ReactPointerEvent<HTMLDivElement>,
    track: Track,
    itemId: string,
    kind: Dragging["kind"],
  ) {
    // Locked tracks: items can be neither selected nor dragged (see Track.locked in types.ts).
    if (track.locked) return;
    ev.stopPropagation();
    ev.preventDefault();
    ev.currentTarget.setPointerCapture(ev.pointerId);
    onSelect([{ trackId: track.id, itemId }], ev.metaKey || ev.ctrlKey);
    setDragging({ trackId: track.id, itemId, kind });
  }

  function onDragMove(ev: ReactPointerEvent<HTMLDivElement>) {
    if (!dragging) return;
    const rect = frameRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return;
    const x = clampPct(((ev.clientX - rect.left) / rect.width) * 100);
    const y = clampPct(((ev.clientY - rect.top) / rect.height) * 100);
    const sel: Selection = { trackId: dragging.trackId, itemId: dragging.itemId };
    if (dragging.kind === "text") dispatch({ type: "setTextPosition", sel, x, y });
    else dispatch({ type: "setStickerPosition", sel, x, y });
  }

  function onDragEnd(ev: ReactPointerEvent<HTMLDivElement>) {
    ev.currentTarget.releasePointerCapture?.(ev.pointerId);
    setDragging(null);
  }

  return (
    <>
      <div className={styles.frame} ref={frameRef}>
        <VideoPlaceholder
          ratio="fill"
          showPlay={false}
          className={styles.surface}
          filter={filter?.cssFilter}
          tint={filter?.tint}
        />

        <div className={styles.overlays}>
          <div className={styles.vignette} />

          <div className={styles.badge}>
            <span className={styles.dot} />
            LIVE 回放
          </div>

          <div className={styles.topRight}>
            {showCover && <div className={styles.coverTag}>封面</div>}
            <div className={styles.filterName}>{filter?.name ?? "無濾鏡"}</div>
          </div>

          {textHits.map(({ track, item }) => {
            const locked = track.locked;
            const selected = isSelected(track.id, item.id);
            const isDraggingThis = dragging?.trackId === track.id && dragging?.itemId === item.id;
            const template = item.style.templateId ? findTemplate(item.style.templateId) : undefined;
            // Templated text gets a slightly bolder stroke on top of whatever the user picked,
            // as a lightweight visual marker that a fancy-word template is applied.
            const strokeWidth = item.style.strokeWidth + (item.style.templateId ? 1.5 : 0);
            return (
              <div
                key={item.id}
                className={[
                  styles.textBlock,
                  locked ? styles.locked : "",
                  isDraggingThis ? styles.dragging : "",
                  selected ? styles.selected : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                style={{
                  left: `${item.x}%`,
                  top: `${item.y}%`,
                  transform: `translate(-50%, -50%) scale(${item.style.scale / 100})`,
                  fontFamily: item.style.fontFamily,
                  fontSize: item.style.fontSize,
                  color: item.style.color,
                  textAlign: item.style.align,
                  WebkitTextStroke: strokeWidth > 0 ? `${strokeWidth}px ${item.style.strokeColor}` : undefined,
                  textShadow: item.style.shadow ? "0 2px 10px rgba(0,0,0,.7)" : undefined,
                }}
                title={template ? `套用模板：${template.name}` : undefined}
                onPointerDown={(ev) => startDrag(ev, track, item.id, "text")}
                onPointerMove={onDragMove}
                onPointerUp={onDragEnd}
              >
                {renderSpans(item.text, item.spans)}
              </div>
            );
          })}

          {stickerHits.map(({ track, item }) => {
            const locked = track.locked;
            const selected = isSelected(track.id, item.id);
            const isDraggingThis = dragging?.trackId === track.id && dragging?.itemId === item.id;
            const size = 64 * (item.scale / 100);
            return (
              <div
                key={item.id}
                className={[
                  styles.stickerWrap,
                  locked ? styles.locked : "",
                  isDraggingThis ? styles.dragging : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                style={{ left: `${item.x}%`, top: `${item.y}%`, width: `${size}px` }}
                onPointerDown={(ev) => startDrag(ev, track, item.id, "sticker")}
                onPointerMove={onDragMove}
                onPointerUp={onDragEnd}
              >
                <AssetThumb label={findSticker(item.assetId)?.name ?? item.assetId} selected={selected} />
              </div>
            );
          })}

          {vfxHits.length > 0 && (
            <div className={styles.vfxStack}>
              {vfxHits.map(({ item }) => (
                <div key={item.id} className={styles.vfxTag}>
                  {findVfx(item.effectId)?.name ?? item.effectId} · {item.intensity}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className={styles.transport}>
        <button type="button" className={styles.play} onClick={onTogglePlay}>
          {playing ? "⏸" : "▶"}
        </button>
        <div className={styles.time}>
          <span className={styles.cur}>{fmtClock(playhead)}</span>{" "}
          <span className={styles.tot}>/ {fmtClock(total)}</span>
        </div>
        <div className={styles.scrub}>
          <div
            className={styles.scrubFill}
            style={{ width: `${total ? Math.min(100, (playhead / total) * 100) : 0}%` }}
          />
        </div>
      </div>
    </>
  );
}
