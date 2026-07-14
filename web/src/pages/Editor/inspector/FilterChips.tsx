import { useState } from "react";
import type { Clip, VideoSegment } from "../../../types";
import { FILTER_ASSETS, FILTER_FAMILY_LABEL, TRANSITIONS } from "../../../mock";
import type { EditorAction } from "../state/editorReducer";
import styles from "./InspectorPanel.module.css";

type Props = {
  clip: Clip;
  segment: VideoSegment | undefined; // the selected segment, if any
  onDispatch: (a: EditorAction) => void;
};

const FAMILIES = [...new Set(FILTER_ASSETS.map((f) => f.family))];

export function FilterChips({ clip, segment, onDispatch }: Props) {
  const [family, setFamily] = useState(FAMILIES[0]);
  const isLast = segment ? clip.segments[clip.segments.length - 1]?.id === segment.id : false;

  return (
    <div className={styles.section}>
      <div className={styles.label}>濾鏡</div>
      <select className={styles.select} value={family} onChange={(ev) => setFamily(ev.target.value)}>
        {FAMILIES.map((f) => (
          <option key={f} value={f}>{FILTER_FAMILY_LABEL[f] ?? f}</option>
        ))}
      </select>

      <div className={styles.chips}>
        {FILTER_ASSETS.filter((f) => f.family === family).map((f) => (
          <button
            key={f.id}
            type="button"
            disabled={!segment}
            className={`${styles.chip} ${segment?.filter === f.id ? styles.on : ""}`}
            onClick={() => segment && onDispatch({ type: "setSegmentFilter", segId: segment.id, filterId: f.id })}
          >
            {f.name}
          </button>
        ))}
      </div>

      {!segment && <p className={styles.hint}>先在 video 軌選一個段落，才能套用濾鏡。</p>}

      {segment && !isLast && (
        <div className={styles.row}>
          <span className={styles.rowLabel}>轉場</span>
          <select
            className={styles.select}
            value={segment.transitionOut ?? "硬切"}
            onChange={(ev) => onDispatch({ type: "setTransition", segId: segment.id, transition: ev.target.value })}
          >
            {TRANSITIONS.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </div>
      )}
    </div>
  );
}
