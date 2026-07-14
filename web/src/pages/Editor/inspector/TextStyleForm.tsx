import type { TextItem, TextTrack } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import styles from "./InspectorPanel.module.css";

type Props = {
  item: TextItem | undefined;
  track: TextTrack | undefined;
  onDispatch: (a: EditorAction) => void;
};

const FONTS = ["Noto Sans TC", "JetBrains Mono", "system-ui"];

export function TextStyleForm({ item, track, onDispatch }: Props) {
  if (!item) return <p className={styles.hint}>先選一句文字（時間軸的 word 軌，或「清單」分頁）。</p>;

  const s = item.style;
  const patch = (p: Partial<typeof s>) => onDispatch({ type: "setTextStyle", itemId: item.id, patch: p });

  return (
    <div>
      <div className={styles.row}>
        <span className={styles.rowLabel}>字型</span>
        <select className={styles.select} value={s.fontFamily} onChange={(e) => patch({ fontFamily: e.target.value })}>
          {FONTS.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>字級</span>
        <input className={styles.slider} type="range" min={10} max={80}
          value={s.fontSize} onChange={(e) => patch({ fontSize: Number(e.target.value) })} />
        <span className={styles.time}>{s.fontSize}px</span>
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>顏色</span>
        <input className={styles.color} type="color" value={s.color} onChange={(e) => patch({ color: e.target.value })} />
        <span className={styles.rowLabel}>描邊</span>
        <input className={styles.color} type="color" value={s.strokeColor} onChange={(e) => patch({ strokeColor: e.target.value })} />
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>描邊粗細</span>
        <input className={styles.slider} type="range" min={0} max={6}
          value={s.strokeWidth} onChange={(e) => patch({ strokeWidth: Number(e.target.value) })} />
        <span className={styles.time}>{s.strokeWidth}px</span>
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>陰影</span>
        <input type="checkbox" checked={s.shadow} onChange={(e) => patch({ shadow: e.target.checked })} />
        <span className={styles.rowLabel}>對齊</span>
        <select className={styles.select} value={s.align}
          onChange={(e) => patch({ align: e.target.value as typeof s.align })}>
          <option value="left">靠左</option>
          <option value="center">置中</option>
          <option value="right">靠右</option>
        </select>
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>左右</span>
        <input className={styles.slider} type="range" min={-400} max={400}
          value={s.dx} onChange={(e) => patch({ dx: Number(e.target.value) })} />
      </div>
      <div className={styles.row}>
        <span className={styles.rowLabel}>上下</span>
        <input className={styles.slider} type="range" min={-400} max={400}
          value={s.dy} onChange={(e) => patch({ dy: Number(e.target.value) })} />
      </div>
      <div className={styles.row}>
        <span className={styles.rowLabel}>大小</span>
        <input className={styles.slider} type="range" min={40} max={150}
          value={s.scale} onChange={(e) => patch({ scale: Number(e.target.value) })} />
      </div>

      {track && (
        <button
          type="button"
          className={styles.apply}
          onClick={() => onDispatch({ type: "applyStyleToTrack", trackId: track.id, style: s })}
        >
          套用到整軌（{track.kind === "subtitle" ? "字幕" : "花字"}）
        </button>
      )}
    </div>
  );
}
