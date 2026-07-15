import { useRef, useState } from "react";
import type { ReactNode, DragEvent as ReactDragEvent, PointerEvent as ReactPointerEvent } from "react";
import type { Clip, Selection, StickerItem, TextItem, TextSpan, Track, VfxItem } from "../../types";
import { activeFilter, itemsAt } from "./state/derive";
import type { EditorAction } from "./state/editorReducer";
import { useCatalogs } from "../../data/catalogs";
import { AssetThumb } from "../../components/AssetThumb";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { ASSET_MIME, type AssetDrag } from "./timeline/TrackLane";
import styles from "./PreviewStage.module.css";

type Props = {
  clip: Clip;
  playhead: number;
  className?: string;
  /** Enables drag-to-position + selection UI. Off by default for the read-only fullscreen preview. */
  interactive?: boolean;
  selection?: Selection[];
  onSelect?: (sel: Selection[], additive: boolean) => void;
  dispatch?: (a: EditorAction) => void;
  /** Renders the expand-to-fullscreen button in the top-right corner when provided. */
  onExpand?: () => void;
  /** Asset-library drag (see timeline/TrackLane's ASSET_MIME) dropped onto the stage, with the
   * drop point as a percent of the frame's own box — same coordinate space as sticker x/y. */
  onDropAsset?: (payload: AssetDrag, xPct: number, yPct: number) => void;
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
 * current playhead. Shared by the inline editor preview (`interactive`, drag-to-position enabled)
 * and the fullscreen modal (read-only, `interactive` off).
 *
 * The filter is applied only to <VideoPlaceholder> (the striped surface); every overlay (text,
 * stickers, vfx tags, ...) lives in the sibling `.overlays` layer so CSS `filter` never reaches
 * it — otherwise picking a filter like "負片衝擊" (invert) would flip overlay text colors too, or
 * "黑白高反差" (grayscale) would desaturate colored captions.
 */
export function PreviewStage({
  clip,
  playhead,
  className,
  interactive = false,
  selection = [],
  onSelect,
  dispatch,
  onExpand,
  onDropAsset,
}: Props) {
  const frameRef = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<Dragging | null>(null);
  const [assetDragOver, setAssetDragOver] = useState(false);
  const { findFilter, findSticker, findTemplate, findVfx } = useCatalogs();

  const filterItem = activeFilter(clip, playhead);
  const filter = filterItem ? findFilter(filterItem.filterId) : undefined;

  const hits = itemsAt(clip, playhead);
  const textHits = hits.filter((h): h is { track: Track; item: TextItem } => h.item.kind === "text");
  const stickerHits = hits.filter((h): h is { track: Track; item: StickerItem } => h.item.kind === "sticker");
  const vfxHits = hits.filter((h): h is { track: Track; item: VfxItem } => h.item.kind === "vfx");

  const isSelected = (trackId: string, itemId: string) =>
    interactive && selection.some((s) => s.trackId === trackId && s.itemId === itemId);

  const showCover = clip.coverAt !== null && Math.abs(playhead - clip.coverAt) <= 0.1;

  function startDrag(
    ev: ReactPointerEvent<HTMLDivElement>,
    track: Track,
    itemId: string,
    kind: Dragging["kind"],
  ) {
    if (!interactive || !dispatch || !onSelect) return;
    // Locked tracks: items can be neither selected nor dragged (see Track.locked in types.ts).
    if (track.locked) return;
    ev.stopPropagation();
    ev.preventDefault();
    ev.currentTarget.setPointerCapture(ev.pointerId);
    onSelect([{ trackId: track.id, itemId }], ev.metaKey || ev.ctrlKey);
    setDragging({ trackId: track.id, itemId, kind });
  }

  function onDragMove(ev: ReactPointerEvent<HTMLDivElement>) {
    if (!interactive || !dragging || !dispatch) return;
    const rect = frameRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return;
    const x = clampPct(((ev.clientX - rect.left) / rect.width) * 100);
    const y = clampPct(((ev.clientY - rect.top) / rect.height) * 100);
    const sel: Selection = { trackId: dragging.trackId, itemId: dragging.itemId };
    if (dragging.kind === "text") dispatch({ type: "setTextPosition", sel, x, y });
    else dispatch({ type: "setStickerPosition", sel, x, y });
  }

  function onDragEnd(ev: ReactPointerEvent<HTMLDivElement>) {
    if (!interactive) return;
    ev.currentTarget.releasePointerCapture?.(ev.pointerId);
    setDragging(null);
  }

  // Asset-library drop target (HTML5 DnD, separate machinery from the pointer-drag above):
  // a sticker/vfx/filter dragged in from the right rail lands wherever the pointer let go.
  function onAssetDragOver(ev: ReactDragEvent<HTMLDivElement>) {
    if (!interactive || !onDropAsset || !ev.dataTransfer.types.includes(ASSET_MIME)) return;
    ev.preventDefault();
    ev.dataTransfer.dropEffect = "copy";
    setAssetDragOver(true);
  }

  function onAssetDragLeave(ev: ReactDragEvent<HTMLDivElement>) {
    // dragleave bubbles from every child boundary crossing (text/sticker overlays sit inside
    // the frame), not just the frame's own edge — ignore it unless the pointer actually left
    // the frame's box, or the ring would flicker every time it crosses a child element.
    const related = ev.relatedTarget as Node | null;
    if (related && frameRef.current?.contains(related)) return;
    setAssetDragOver(false);
  }

  function onAssetDrop(ev: ReactDragEvent<HTMLDivElement>) {
    setAssetDragOver(false);
    if (!interactive || !onDropAsset) return;
    const raw = ev.dataTransfer.getData(ASSET_MIME);
    if (!raw) return;
    ev.preventDefault();
    let payload: AssetDrag;
    try {
      payload = JSON.parse(raw) as AssetDrag;
    } catch {
      return;
    }
    const rect = frameRef.current?.getBoundingClientRect();
    const x = rect ? clampPct(((ev.clientX - rect.left) / rect.width) * 100) : 50;
    const y = rect ? clampPct(((ev.clientY - rect.top) / rect.height) * 100) : 50;
    onDropAsset(payload, x, y);
  }

  return (
    <div
      className={`${styles.frame} ${className ?? ""} ${assetDragOver ? styles.dropTarget : ""}`}
      ref={frameRef}
      onDragOver={onAssetDragOver}
      onDragLeave={onAssetDragLeave}
      onDrop={onAssetDrop}
    >
      <VideoPlaceholder
        ratio="fill"
        showPlay={false}
        className={styles.surface}
        filter={filter?.cssFilter}
        tint={filter?.tint}
      />

      <div className={styles.overlays}>
        <div className={styles.vignette} />

        {(onExpand || showCover) && (
          <div className={styles.topRight}>
            {onExpand && (
              <button type="button" className={styles.expandBtn} title="放大預覽" onClick={onExpand}>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                  <path d="M9 4H4v5" />
                  <path d="M15 4h5v5" />
                  <path d="M9 20H4v-5" />
                  <path d="M15 20h5v-5" />
                </svg>
              </button>
            )}
            {showCover && <div className={styles.coverTag}>封面</div>}
          </div>
        )}

        {textHits.map(({ track, item }) => {
          const staticItem = !interactive || track.locked;
          const selected = isSelected(track.id, item.id);
          const isDraggingThis = interactive && dragging?.trackId === track.id && dragging?.itemId === item.id;
          const template = item.style.templateId ? findTemplate(item.style.templateId) : undefined;
          // Templated text gets a slightly bolder stroke on top of whatever the user picked,
          // as a lightweight visual marker that a fancy-word template is applied.
          const strokeWidth = item.style.strokeWidth + (item.style.templateId ? 1.5 : 0);
          return (
            <div
              key={item.id}
              className={[
                styles.textBlock,
                staticItem ? styles.locked : "",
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
          const staticItem = !interactive || track.locked;
          const isDraggingThis = interactive && dragging?.trackId === track.id && dragging?.itemId === item.id;
          const size = 64 * (item.scale / 100);
          const selected = isSelected(track.id, item.id);
          return (
            <div
              key={item.id}
              className={[
                styles.stickerWrap,
                staticItem ? styles.locked : "",
                isDraggingThis ? styles.dragging : "",
              ]
                .filter(Boolean)
                .join(" ")}
              style={{ left: `${item.x}%`, top: `${item.y}%`, width: `${size}px` }}
              onPointerDown={(ev) => startDrag(ev, track, item.id, "sticker")}
              onPointerMove={onDragMove}
              onPointerUp={onDragEnd}
            >
              <AssetThumb
                label={findSticker(item.assetId)?.name ?? item.assetId}
                thumbnailUrl={findSticker(item.assetId)?.thumbnailUrl}
                selected={selected}
              />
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
  );
}
