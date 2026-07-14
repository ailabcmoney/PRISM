import type { Clip, Selection } from "../../../types";
import { findFx } from "../../../mock";
import { t2x, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  clip: Clip;
  view: View;
  width: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function VfxTrack({ clip, view, width, selection, onSelect }: Props) {
  const isOn = (id: string) => selection.some((s) => s.kind === "vfx" && s.id === id);

  return (
    <div className={styles.track}>
      {clip.vfx.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        const asset = findFx(item.effectId);
        return (
          <button
            key={item.id}
            type="button"
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onClick={(ev) => onSelect([{ kind: "vfx", id: item.id }], ev.metaKey || ev.ctrlKey)}
            title={`${asset?.name ?? item.effectId}：${item.text}`}
          >
            <div className={styles.blockTitle}>{item.text}</div>
            <div className={styles.blockSub}>{asset?.name ?? item.effectId}</div>
          </button>
        );
      })}
    </div>
  );
}
