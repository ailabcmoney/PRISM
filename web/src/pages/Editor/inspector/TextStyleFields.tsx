import type { TextStyle } from "../../../types";
import { Select } from "../../../components/Select";
import styles from "./InspectorPanel.module.css";

const FONT_OPTIONS = [
  { value: "jf-openhuninn", label: "粉圓體" },
  { value: "Noto Sans TC", label: "Noto Sans TC" },
  { value: "Noto Serif TC", label: "Noto Serif TC" },
  { value: "Microsoft JhengHei", label: "微軟正黑體" },
  { value: "PingFang TC", label: "蘋方" },
  { value: "system-ui", label: "系統預設" },
];

const ALIGN_OPTIONS = [
  { value: "left", label: "靠左" },
  { value: "center", label: "置中" },
  { value: "right", label: "靠右" },
];

type Props = {
  style: TextStyle;
  onChange: (patch: Partial<TextStyle>) => void;
};

/**
 * The full text-style form (font, size, color, stroke, shadow, bold/italic/strikethrough,
 * background, align, scale). Shared by 樣式's
 * pre-add flow (local style state, before the text item exists) and its edit flow (patches the
 * selected item directly) — see StyleTab.tsx.
 */
export function TextStyleFields({ style, onChange }: Props) {
  return (
    <div className={styles.section}>
      <div className={styles.sectionTitle}>文字樣式</div>

      <div className={styles.field}>
        <span className={styles.fieldLabel}>字型</span>
        <div className={styles.fieldControl}>
          <Select value={style.fontFamily} options={FONT_OPTIONS} onChange={(v) => onChange({ fontFamily: v })} />
        </div>
      </div>

      <div className={styles.fieldRow}>
        <div className={styles.field}>
          <span className={styles.fieldLabel}>字級</span>
          <input
            className={styles.numInput}
            type="number"
            value={style.fontSize}
            onChange={(e) => onChange({ fontSize: Number(e.target.value) })}
          />
        </div>
        <div className={styles.field}>
          <span className={styles.fieldLabel}>顏色</span>
          <input
            className={styles.colorInput}
            type="color"
            value={style.color}
            onChange={(e) => onChange({ color: e.target.value })}
          />
        </div>
      </div>

      <div className={styles.fieldRow}>
        <div className={styles.field}>
          <span className={styles.fieldLabel}>描邊</span>
          <input
            className={styles.numInput}
            type="number"
            min={0}
            value={style.strokeWidth}
            onChange={(e) => onChange({ strokeWidth: Number(e.target.value) })}
          />
        </div>
        <div className={styles.field}>
          <span className={styles.fieldLabel}>描邊色</span>
          <input
            className={styles.colorInput}
            type="color"
            value={style.strokeColor}
            onChange={(e) => onChange({ strokeColor: e.target.value })}
          />
        </div>
      </div>

      {/* Icon toggles (bold / italic / strikethrough / shadow / background) — same look as the 快速 tab. */}
      <div className={styles.quickRow}>
        <button
          type="button"
          title="粗體"
          className={`${styles.quickBtn} ${style.bold ? styles.on : ""}`}
          style={{ fontWeight: 700 }}
          onClick={() => onChange({ bold: !style.bold })}
        >
          B
        </button>
        <button
          type="button"
          title="斜體"
          className={`${styles.quickBtn} ${style.italic ? styles.on : ""}`}
          style={{ fontStyle: "italic" }}
          onClick={() => onChange({ italic: !style.italic })}
        >
          I
        </button>
        <button
          type="button"
          title="刪除線"
          className={`${styles.quickBtn} ${style.strikethrough ? styles.on : ""}`}
          style={{ textDecoration: "line-through" }}
          onClick={() => onChange({ strikethrough: !style.strikethrough })}
        >
          S
        </button>
        <button
          type="button"
          title="陰影"
          className={`${styles.quickBtn} ${style.shadow ? styles.on : ""}`}
          style={{ textShadow: "1.5px 1.5px 1px rgba(0,0,0,.9)" }}
          onClick={() => onChange({ shadow: !style.shadow })}
        >
          A
        </button>
        <button
          type="button"
          title="背景"
          aria-label="背景"
          className={`${styles.quickBtn} ${style.background !== null ? styles.on : ""}`}
          // Toggling on restores the last colour (or defaults to black); off clears to null.
          onClick={() => onChange({ background: style.background !== null ? null : (style.background ?? "#000000") })}
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden>
            <rect x="4" y="4" width="16" height="16" rx="3" fill="currentColor" opacity="0.3" />
            <rect x="4" y="4" width="16" height="16" rx="3" />
          </svg>
        </button>
      </div>

      {style.background !== null && (
        <div className={styles.field}>
          <span className={styles.fieldLabel}>背景色</span>
          <input
            className={styles.colorInput}
            type="color"
            value={style.background}
            onChange={(e) => onChange({ background: e.target.value })}
          />
        </div>
      )}

      <div className={styles.field}>
        <span className={styles.fieldLabel}>對齊</span>
        <div className={styles.fieldControl}>
          <Select
            value={style.align}
            options={ALIGN_OPTIONS}
            onChange={(v) => onChange({ align: v as TextStyle["align"] })}
          />
        </div>
      </div>

      <div className={styles.field}>
        <span className={styles.fieldLabel}>大小</span>
        <input
          className={styles.numInput}
          type="number"
          min={40}
          max={150}
          value={style.scale}
          onChange={(e) => onChange({ scale: Number(e.target.value) })}
        />
      </div>
    </div>
  );
}
