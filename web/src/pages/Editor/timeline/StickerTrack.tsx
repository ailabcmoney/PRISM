import type { Clip, Selection } from "../../../types";
import { findSticker } from "../../../mock";
import { t2x, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  clip: Clip;
  view: View;
  width: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function StickerTrack({ clip, view, width, selection, onSelect }: Props) {
  const isOn = (id: string) => selection.some((s) => s.kind === "sticker" && s.id === id);

  return (
    <div className={styles.track}>
      {clip.stickers.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        const asset = findSticker(item.assetId);
        return (
          <button
            key={item.id}
            type="button"
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onClick={(ev) => onSelect([{ kind: "sticker", id: item.id }], ev.metaKey || ev.ctrlKey)}
            title={asset?.name ?? item.assetId}
          >
            <div className={styles.blockTitle}>{asset?.name ?? item.assetId}</div>
          </button>
        );
      })}
    </div>
  );
}
