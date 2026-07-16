import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode, DragEvent as ReactDragEvent, PointerEvent as ReactPointerEvent } from "react";
import type { Clip, Selection, StickerItem, TextItem, TextSpan, TextStyle, Track, VfxItem } from "../../types";
import { activeFilter, itemsAt, sourceTimeAt } from "./state/derive";
import type { EditorAction } from "./state/editorReducer";
import { useCatalogs } from "../../data/catalogs";
import { AssetThumb } from "../../components/AssetThumb";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { sourceUrl } from "../../lib/api";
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
  /** Asset-library drag (see timeline/TrackLane's ASSET_MIME) dropped onto the stage, with the
   * drop point as a percent of the frame's own box — same coordinate space as sticker x/y. */
  onDropAsset?: (payload: AssetDrag, xPct: number, yPct: number) => void;
};

type Dragging = { trackId: string; itemId: string; kind: "text" | "sticker" };

const clampPct = (v: number) => Math.min(100, Math.max(0, v));

/** Fixed design canvas the whole preview is composed on (9:16); overlays and the filtered
 * surface are laid out in this coordinate space, then the canvas is scaled as a unit to fit
 * whatever real container it's rendered into (inline stage, fullscreen modal, export page). */
// Match the backend production canvas (backend/render/filtergraph.py CANVAS_W/H = 1080x1920)
// so subtitle/title fontSize values (authored in 1080 space) render at the correct relative size.
const DESIGN_W = 1080;
const DESIGN_H = 1920;

/** Fancy-word template look per family, mirrored from the backend's family visual identity
 * (backend/catalog/templates.py FAMILY_COLOR_TAG comments: each family's fontcolor/border).
 * Applied to templated text so different templates render visibly differently. */
const FAMILY_STYLE: Record<string, Partial<TextStyle>> = {
  baofxiao: { color: "#ffe14d", strokeColor: "#000000", strokeWidth: 3 }, // bright yellow
  baochong: { color: "#ffd76a", strokeColor: "#000000", strokeWidth: 3 }, // golden yellow
  biaoti: { color: "#ffffff", strokeColor: "#000000", strokeWidth: 3 }, // white fill, black stroke
  chaofeng: { color: "#7be8ff", strokeColor: "#00303f", strokeWidth: 3 }, // cyan
  ganga: { color: "#c3c9d6", strokeColor: "#000000", strokeWidth: 2 }, // gray
  jingxia: { color: "#ff5252", strokeColor: "#000000", strokeWidth: 3 }, // red
  jinju: { color: "#f4e2b8", strokeColor: "#3a2f14", strokeWidth: 2 }, // cream
  ktv: { color: "#ffffff", strokeColor: "#ff2bd0", strokeWidth: 3 }, // white + pink stroke
  retie: { color: "#ff7a2f", strokeColor: "#000000", strokeWidth: 3 }, // orange
  xuannian: { color: "#eaf2ff", strokeColor: "#1a2740", strokeWidth: 2 }, // cool white
};

/** Character-level CSS for a text run: base item style, optionally overridden by a span patch.
 * Background is handled at the text-block level (one continuous box for the whole item), not
 * per run, so runs never carry background/padding/borderRadius here. */
function runCss(base: TextStyle, patch?: Partial<TextStyle>): CSSProperties {
  const s = { ...base, ...(patch ?? {}) };
  const deco = [s.strikethrough ? "line-through" : ""].filter(Boolean).join(" ");
  return {
    color: s.color,
    fontWeight: s.bold ? 700 : 400,
    fontStyle: s.italic ? "italic" : "normal",
    textDecoration: deco || undefined,
    WebkitTextStroke: s.strokeWidth > 0 ? `${s.strokeWidth}px ${s.strokeColor}` : undefined,
    // Draw the stroke behind the fill so CJK glyph strokes aren't eaten by the outline.
    paintOrder: "stroke",
  };
}

/** Split `text` into runs per `spans` (character index ranges). Base runs use the item style;
 * covered ranges layer the span's style patch on top. Defensive against unsorted / out-of-range /
 * overlapping spans. */
function renderSpans(text: string, spans: TextSpan[], base: TextStyle): ReactNode {
  const sorted = [...spans]
    .map((s) => ({ start: Math.max(0, Math.min(s.start, text.length)), length: Math.max(0, s.length), style: s.style }))
    .sort((a, b) => a.start - b.start);
  const nodes: ReactNode[] = [];
  let cursor = 0;
  sorted.forEach((s, i) => {
    const start = Math.max(cursor, s.start);
    const end = Math.min(text.length, start + s.length);
    if (start >= end) return;
    if (start > cursor) nodes.push(<span key={`t${i}`} style={runCss(base)}>{text.slice(cursor, start)}</span>);
    nodes.push(<span key={`s${i}`} style={runCss(base, s.style)}>{text.slice(start, end)}</span>);
    cursor = end;
  });
  if (cursor < text.length) nodes.push(<span key="tail" style={runCss(base)}>{text.slice(cursor)}</span>);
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
  onDropAsset,
}: Props) {
  const frameRef = useRef<HTMLDivElement>(null);
  const fitRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<Dragging | null>(null);
  const [assetDragOver, setAssetDragOver] = useState(false);
  const { findFilter, findSticker, findTemplate, findVfx } = useCatalogs();
  // Real width of the `.fit` container; the `.canvas` (fixed at DESIGN_W x DESIGN_H) is scaled
  // by canvasW / DESIGN_W so every overlay's design-space px scales uniformly with it.
  const [canvasW, setCanvasW] = useState(DESIGN_W);

  useLayoutEffect(() => {
    const el = fitRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width;
      if (w) setCanvasW(w);
    });
    ro.observe(el);
    setCanvasW(el.clientWidth || DESIGN_W);
    return () => ro.disconnect();
  }, []);

  const scale = canvasW / DESIGN_W;

  const filterItem = activeFilter(clip, playhead);
  const filter = filterItem ? findFilter(filterItem.filterId) : undefined;

  // 真原片預覽（seek-follow）：<video> 播來源直播原檔,依 playhead 映射回原片時間 seek。
  const videoElRef = useRef<HTMLVideoElement>(null);
  const [videoFailed, setVideoFailed] = useState(false);
  useEffect(() => {
    setVideoFailed(false);
  }, [clip.sessionId]);
  const showVideo = Boolean(clip.sessionId) && !videoFailed;
  const sourceTime = showVideo ? sourceTimeAt(clip, playhead) : undefined;
  useEffect(() => {
    const v = videoElRef.current;
    if (!v || sourceTime === undefined) return;
    if (Math.abs(v.currentTime - sourceTime) > 0.05) {
      try {
        v.currentTime = sourceTime;
      } catch {
        /* metadata 尚未載入,onLoadedMetadata 會補 */
      }
    }
  }, [sourceTime]);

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
    // Use the scaled `.canvas` box (not `.fit`/`.frame`) so x/y percentages stay correct
    // regardless of the real container size — they're always relative to the canvas itself.
    const rect = canvasRef.current?.getBoundingClientRect();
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
    const rect = canvasRef.current?.getBoundingClientRect();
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
      <div className={styles.fit} ref={fitRef}>
        <div
          className={styles.canvas}
          ref={canvasRef}
          style={{ width: DESIGN_W, height: DESIGN_H, transform: `scale(${scale})` }}
        >
          {showVideo ? (
            <div className={styles.surface}>
              <video
                ref={videoElRef}
                className={styles.video}
                src={sourceUrl(clip.sessionId)}
                muted
                playsInline
                preload="auto"
                style={{ filter: filter?.cssFilter }}
                onLoadedMetadata={() => {
                  const v = videoElRef.current;
                  if (v && sourceTime !== undefined) v.currentTime = sourceTime;
                }}
                onError={() => setVideoFailed(true)}
              />
              {filter?.tint && <div className={styles.videoTint} style={{ background: filter.tint }} />}
            </div>
          ) : (
            <VideoPlaceholder
              ratio="fill"
              showPlay={false}
              className={styles.surface}
              filter={filter?.cssFilter}
              tint={filter?.tint}
            />
          )}

          <div className={styles.overlays}>
            <div className={styles.vignette} />

            {showCover && (
              <div className={styles.topRight}>
                <div className={styles.coverTag}>封面</div>
              </div>
            )}

            {textHits.map(({ track, item }) => {
              const staticItem = !interactive || track.locked;
              const selected = isSelected(track.id, item.id);
              const isDraggingThis = interactive && dragging?.trackId === track.id && dragging?.itemId === item.id;
              const template = item.style.templateId ? findTemplate(item.style.templateId) : undefined;
              // Apply the template family's look (color/stroke) on top of the item style so each
              // fancy-word template renders visibly differently; falls back to no change if the
              // family has no mapping.
              const famStyle = template ? FAMILY_STYLE[template.family] : undefined;
              const baseStyle: TextStyle = { ...item.style, ...(famStyle ?? {}) };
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
                    fontFamily: `${item.style.fontFamily}, "Noto Sans TC", sans-serif`,
                    fontSize: item.style.fontSize,
                    textAlign: item.style.align,
                    fontWeight: item.style.bold ? 700 : 400,
                    fontStyle: item.style.italic ? "italic" : "normal",
                    textShadow: item.style.shadow ? "0 2px 10px rgba(0,0,0,.7)" : undefined,
                    // One continuous background box for the whole text block, rather than a
                    // per-run box — otherwise "black box behind white text" reads as one small
                    // square per run instead of a single caption bar.
                    background: item.style.background ?? undefined,
                    padding: item.style.background ? "2px 8px" : undefined,
                    borderRadius: item.style.background ? "6px" : undefined,
                  }}
                  title={template ? `套用模板：${template.name}` : undefined}
                  onPointerDown={(ev) => startDrag(ev, track, item.id, "text")}
                  onPointerMove={onDragMove}
                  onPointerUp={onDragEnd}
                >
                  {renderSpans(item.text, item.spans, baseStyle)}
                </div>
              );
            })}

            {stickerHits.map(({ track, item }) => {
              const staticItem = !interactive || track.locked;
              const isDraggingThis = interactive && dragging?.trackId === track.id && dragging?.itemId === item.id;
              const size = 170 * (item.scale / 100);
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
      </div>
    </div>
  );
}
