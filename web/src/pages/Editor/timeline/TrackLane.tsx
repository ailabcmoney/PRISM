import type { DragEvent as ReactDragEvent, PointerEvent as ReactPointerEvent } from "react";
import type { Selection, Track, TrackItem } from "../../../types";
import { useCatalogs } from "../../../data/catalogs";
import { t2x, x2t, type View } from "./geometry";
import styles from "./Track.module.css";

/** MIME type for asset-library drag payloads; the (not-yet-rebuilt) asset library drags with this. */
export const ASSET_MIME = "application/x-prism-asset";
export type AssetDrag = { kind: Track["kind"]; id: string };

type Props = {
  track: Track;
  view: View;
  width: number;
  selection: Selection[];
  onBlockPointerDown: (
    ev: ReactPointerEvent<HTMLDivElement>,
    sel: Selection,
    mode: "move" | "resize-start" | "resize-end",
  ) => void;
  onDropAsset: (assetId: string, atSec: number) => void;
};

type CatalogFinders = Pick<ReturnType<typeof useCatalogs>, "findSticker" | "findVfx" | "findFilter">;

function labelFor(item: TrackItem, cat: CatalogFinders): string {
  switch (item.kind) {
    case "text":
      return item.text;
    case "sticker":
      return cat.findSticker(item.assetId)?.name ?? item.assetId;
    case "vfx":
      return cat.findVfx(item.effectId)?.name ?? item.effectId;
    case "filter":
      return cat.findFilter(item.filterId)?.name ?? item.filterId;
  }
}

/** One generic overlay track (text / sticker / vfx / filter) — renders its items and accepts asset drops. */
export function TrackLane({ track, view, width, selection, onBlockPointerDown, onDropAsset }: Props) {
  const cat = useCatalogs();
  const isOn = (id: string) => selection.some((s) => s.trackId === track.id && s.itemId === id);

  // Locked tracks must not respond to pointer or drop interaction at all. This used to be
  // enforced only via the .locked CSS class (pointer-events: none), which does not cover drop
  // events; the handlers below are now omitted entirely (not just early-returned) when locked,
  // so there is nothing left listening regardless of how the event reaches the DOM node.
  const handleDragOver = track.locked
    ? undefined
    : (ev: ReactDragEvent<HTMLDivElement>) => {
        if (ev.dataTransfer.types.includes(ASSET_MIME)) {
          ev.preventDefault();
          ev.dataTransfer.dropEffect = "copy";
        }
      };

  const handleDrop = track.locked
    ? undefined
    : (ev: ReactDragEvent<HTMLDivElement>) => {
        const raw = ev.dataTransfer.getData(ASSET_MIME);
        if (!raw) return;
        ev.preventDefault();
        let payload: AssetDrag;
        try {
          payload = JSON.parse(raw) as AssetDrag;
        } catch {
          return;
        }
        if (payload.kind !== track.kind) return; // dropped on the wrong kind of track; ignore
        const x = ev.clientX - ev.currentTarget.getBoundingClientRect().left;
        onDropAsset(payload.id, Math.max(0, x2t(x, view, width)));
      };

  return (
    <div
      className={`${styles.track} ${track.locked ? styles.locked : ""}`}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
    >
      {track.items.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        const sel: Selection = { trackId: track.id, itemId: item.id };
        const label = labelFor(item, cat);
        return (
          <div
            key={item.id}
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""} ${track.locked ? styles.locked : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onPointerDown={track.locked ? undefined : (ev) => onBlockPointerDown(ev, sel, "move")}
            title={label}
          >
            <div
              className={`${styles.handle} ${styles.handleStart}`}
              onPointerDown={track.locked ? undefined : (ev) => onBlockPointerDown(ev, sel, "resize-start")}
            />
            <div className={styles.blockTitle}>{label}</div>
            <div
              className={`${styles.handle} ${styles.handleEnd}`}
              onPointerDown={track.locked ? undefined : (ev) => onBlockPointerDown(ev, sel, "resize-end")}
            />
          </div>
        );
      })}
    </div>
  );
}
