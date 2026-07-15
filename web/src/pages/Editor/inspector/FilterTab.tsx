import { useState, type DragEvent } from "react";
import { FILTER_FAMILY_LABEL, TRANSITIONS } from "../../../data/uiConstants";
import { useCatalogs } from "../../../data/catalogs";
import { Select } from "../../../components/Select";
import { AssetThumb } from "../../../components/AssetThumb";
import { findItem } from "../state/derive";
import { ASSET_MIME } from "../timeline/TrackLane";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

const ALL_FAMILY = "全部";

function handleDragStart(ev: DragEvent, id: string) {
  ev.dataTransfer.setData(ASSET_MIME, JSON.stringify({ kind: "filter", id }));
  ev.dataTransfer.effectAllowed = "copy";
}

/** 濾鏡分頁: filter catalog (drag onto a filter track, or click to swap when a filter block is selected), plus transitions for the selected video segment. */
export function FilterTab({ clip, selection, dispatch }: TabProps) {
  const [family, setFamily] = useState(ALL_FAMILY);

  const { filters } = useCatalogs();
  const FAMILY_OPTIONS = [
    { value: ALL_FAMILY, label: ALL_FAMILY },
    ...Array.from(new Set(filters.map((a) => a.family))).map((f) => ({
      value: f,
      label: FILTER_FAMILY_LABEL[f] ?? f,
    })),
  ];

  const sel = primarySelection(selection);
  const item = sel ? findItem(clip, sel) : undefined;
  const filterItem = item && item.kind === "filter" ? item : undefined;

  const segIndex = sel && sel.trackId === "video" ? clip.segments.findIndex((s) => s.id === sel.itemId) : -1;
  const showTransition = segIndex >= 0 && segIndex < clip.segments.length - 1;
  const segment = showTransition ? clip.segments[segIndex] : undefined;

  const assets = filters.filter((a) => family === ALL_FAMILY || a.family === family);

  function pickFilter(id: string) {
    if (sel && filterItem) dispatch({ type: "setFilterAsset", sel, filterId: id });
  }

  return (
    <>
      {showTransition && segment && (
        <div className={styles.section}>
          <div className={styles.sectionTitle}>轉場</div>
          <Select
            value={segment.transitionOut ?? TRANSITIONS[0]}
            options={TRANSITIONS.map((t) => ({ value: t, label: t }))}
            onChange={(v) => dispatch({ type: "setTransition", segId: segment.id, transition: v })}
          />
        </div>
      )}

      <div className={styles.section}>
        <div className={styles.sectionTitle}>濾鏡</div>
        <Select value={family} options={FAMILY_OPTIONS} onChange={setFamily} />
        <div className={styles.grid}>
          {assets.map((a) => (
            <div
              key={a.id}
              draggable
              onDragStart={(e) => handleDragStart(e, a.id)}
              onClick={() => pickFilter(a.id)}
              role="button"
              tabIndex={0}
            >
              <AssetThumb label={a.name} thumbnailUrl={a.thumbnailUrl} selected={filterItem?.filterId === a.id} />
            </div>
          ))}
        </div>
        {assets.length === 0 && <div className={styles.empty}>沒有符合的濾鏡</div>}
      </div>
    </>
  );
}
