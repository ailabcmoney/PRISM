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

      <label className={styles.checkboxField}>
        <input type="checkbox" checked={style.shadow} onChange={(e) => onChange({ shadow: e.target.checked })} />
        <span>陰影</span>
      </label>

      <label className={styles.checkboxField}>
        <input type="checkbox" checked={style.bold} onChange={(e) => onChange({ bold: e.target.checked })} />
        <span>粗體</span>
      </label>

      <label className={styles.checkboxField}>
        <input type="checkbox" checked={style.italic} onChange={(e) => onChange({ italic: e.target.checked })} />
        <span>斜體</span>
      </label>

      <label className={styles.checkboxField}>
        <input
          type="checkbox"
          checked={style.strikethrough}
          onChange={(e) => onChange({ strikethrough: e.target.checked })}
        />
        <span>刪除線</span>
      </label>

      <div className={styles.fieldRow}>
        <label className={styles.checkboxField}>
          <input
            type="checkbox"
            checked={style.background !== null}
            // Toggling on restores the last colour (or defaults to black); off clears to null.
            onChange={(e) => onChange({ background: e.target.checked ? (style.background ?? "#000000") : null })}
          />
          <span>背景</span>
        </label>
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
      </div>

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
