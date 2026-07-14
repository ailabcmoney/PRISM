import type { Clip, Selection } from "../../../types";
import { findSticker } from "../../../mock";
import { ASSET_MIME, type AssetDrag } from "../library/AssetLibrary";
import { t2x, x2t, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  clip: Clip;
  view: View;
  width: number;
  selection: Selection[];
  onBlockPointerDown: (ev: React.PointerEvent, sel: Selection, mode: "move" | "resize-start" | "resize-end") => void;
  onDropAsset: (assetId: string, atSec: number) => void;
};

export function StickerTrack({ clip, view, width, selection, onBlockPointerDown, onDropAsset }: Props) {
  const isOn = (id: string) => selection.some((s) => s.kind === "sticker" && s.id === id);

  return (
    <div
      className={styles.track}
      onDragOver={(ev) => {
        if (ev.dataTransfer.types.includes(ASSET_MIME)) {
          ev.preventDefault();
          ev.dataTransfer.dropEffect = "copy";
        }
      }}
      onDrop={(ev) => {
        const raw = ev.dataTransfer.getData(ASSET_MIME);
        if (!raw) return;
        ev.preventDefault();
        const payload = JSON.parse(raw) as AssetDrag;
        const expected = "sticker";
        if (payload.kind !== expected) return;
        const x = ev.clientX - ev.currentTarget.getBoundingClientRect().left;
        onDropAsset(payload.id, Math.max(0, x2t(x, view, width)));
      }}
    >
      {clip.stickers.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        const asset = findSticker(item.assetId);
        return (
          <div
            key={item.id}
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "sticker", id: item.id }, "move")}
            title={asset?.name ?? item.assetId}
          >
            <div
              className={`${styles.handle} ${styles.handleStart}`}
              onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "sticker", id: item.id }, "resize-start")}
            />
            <div className={styles.blockTitle}>{asset?.name ?? item.assetId}</div>
            <div
              className={`${styles.handle} ${styles.handleEnd}`}
              onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "sticker", id: item.id }, "resize-end")}
            />
          </div>
        );
      })}
    </div>
  );
}
