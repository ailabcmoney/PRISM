import { useMemo, useState, type DragEvent } from "react";
import { useCatalogs } from "../../../data/catalogs";
import { SearchInput } from "../../../components/SearchInput";
import { AssetThumb } from "../../../components/AssetThumb";
import { findItem } from "../state/derive";
import { ASSET_MIME } from "../timeline/TrackLane";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

function handleDragStart(ev: DragEvent, id: string) {
  ev.dataTransfer.setData(ASSET_MIME, JSON.stringify({ kind: "vfx", id }));
  ev.dataTransfer.effectAllowed = "copy";
}

/** 特效分頁: screen-effect catalog (drag onto a vfx track), plus the selected effect block's intensity. */
export function VfxTab({ clip, selection, dispatch }: TabProps) {
  const { vfx: vfxAssets } = useCatalogs();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("全部");

  const categories = useMemo(
    () => ["全部", ...Array.from(new Set(vfxAssets.map((a) => a.category)))],
    [vfxAssets],
  );

  const sel = primarySelection(selection);
  const item = sel ? findItem(clip, sel) : undefined;
  const vfx = item && item.kind === "vfx" ? item : undefined;

  const assets = vfxAssets.filter(
    (a) => (category === "全部" || a.category === category) && (!search || a.name.includes(search)),
  );

  return (
    <>
      {sel && vfx && (
        <div className={styles.section}>
          <div className={styles.sectionTitle}>選取的特效</div>
          <div className={styles.propBlock}>
            <div className={styles.sliderField}>
              <div className={styles.sliderHead}>
                <span>強度</span>
                <b>{vfx.intensity}</b>
              </div>
              <input
                type="range"
                min={40}
                max={150}
                value={vfx.intensity}
                onChange={(e) => dispatch({ type: "setVfxIntensity", sel, intensity: Number(e.target.value) })}
              />
            </div>
          </div>
        </div>
      )}

      <div className={styles.section}>
        <div className={styles.sectionTitle}>特效素材</div>
        <SearchInput value={search} onChange={setSearch} placeholder="搜尋特效" />
        <div className={styles.chips}>
          {categories.map((c) => (
            <button
              key={c}
              type="button"
              className={`${styles.chip} ${category === c ? styles.on : ""}`}
              onClick={() => setCategory(c)}
            >
              {c}
            </button>
          ))}
        </div>
        <div className={styles.grid}>
          {assets.map((a) => (
            <div key={a.id} draggable onDragStart={(e) => handleDragStart(e, a.id)}>
              <AssetThumb label={a.name} thumbnailUrl={a.thumbnailUrl} selected={vfx?.effectId === a.id} />
            </div>
          ))}
        </div>
        {assets.length === 0 && <div className={styles.empty}>沒有符合的特效</div>}
      </div>
    </>
  );
}
