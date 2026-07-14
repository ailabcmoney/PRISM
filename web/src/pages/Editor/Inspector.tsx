import type { Segment } from "../../types";
import { EFFECTS, FILTERS } from "../../mock";
import styles from "./Inspector.module.css";

type Props = {
  seg: Segment;
  segIndex: number;
  segCount: number;
  onPatch: (patch: Partial<Segment>) => void;
  onDelete: () => void;
};

export function Inspector({ seg, segIndex, segCount, onPatch, onDelete }: Props) {
  return (
    <>
      <div className={styles.head}>
        <div className={styles.headLeft}>
          <div className={styles.tagChip}>{seg.tag}</div>
          <span className={styles.segN}>段 {segIndex + 1}／{segCount}</span>
        </div>
        <button type="button" className={styles.delete} onClick={onDelete} title="刪除此段">
          🗑 刪段
        </button>
      </div>

      <div className={styles.body}>
        <div className={styles.why}>
          <div className={styles.whyHead}>AI 為什麼選這段</div>
          <div className={styles.scoreRow}>
            <div className={styles.score}>{seg.score}</div>
            <div className={styles.scoreLabel}>高光分數<br />{seg.signalLabel}</div>
          </div>
          <div className={styles.trigger}>
            <span className={styles.triggerHint}>↳ 觸發留言　</span>
            <b className={styles.triggerUser}>{seg.trigUser}</b>
            <br />
            <span className={styles.triggerText}>「{seg.trigText}」</span>
          </div>
        </div>

        <label>
          <div className={styles.label}>字幕（逐字稿）</div>
          <input
            className={styles.input}
            type="text"
            value={seg.subtitle}
            onChange={(e) => onPatch({ subtitle: e.target.value })}
          />
        </label>

        <div className={styles.two}>
          <label style={{ minWidth: 0 }}>
            <div className={styles.label}>特效字</div>
            <select className={styles.select} value={seg.effect} onChange={(e) => onPatch({ effect: e.target.value })}>
              {EFFECTS.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>
          <label style={{ minWidth: 0 }}>
            <div className={styles.label}>濾鏡</div>
            <select className={styles.select} value={seg.filter} onChange={(e) => onPatch({ filter: e.target.value })}>
              {FILTERS.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>
        </div>

        <div>
          <div className={styles.label} style={{ marginBottom: 11 }}>特效字位置與大小</div>
          <div className={styles.sliderRow}>
            <span className={styles.sliderLabel}>左右</span>
            <input className={styles.slider} type="range" min={-400} max={400}
              value={seg.dx} onChange={(e) => onPatch({ dx: Number(e.target.value) })} />
          </div>
          <div className={styles.sliderRow}>
            <span className={styles.sliderLabel}>上下</span>
            <input className={styles.slider} type="range" min={-400} max={400}
              value={seg.dy} onChange={(e) => onPatch({ dy: Number(e.target.value) })} />
          </div>
          <div className={styles.sliderRow}>
            <span className={styles.sliderLabel}>大小</span>
            <input className={styles.slider} type="range" min={40} max={150}
              value={seg.scale} onChange={(e) => onPatch({ scale: Number(e.target.value) })} />
          </div>
        </div>

        <div className={styles.hint}>
          <span style={{ flex: "none" }}>⚡</span>
          <span>改動只會 <b className={styles.hintAccent}>重算這一段</b>，其他段不受影響 —— 秒級預覽。</span>
        </div>
      </div>
    </>
  );
}
