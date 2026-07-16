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
  ev.dataTransfer.setData(ASSET_MIME, JSON.stringify({ kind: "sticker", id }));
  ev.dataTransfer.effectAllowed = "copy";
}

/** 貼圖分頁: sticker catalog (drag onto a sticker track), plus the selected sticker block's x/y/scale. */
export function StickerTab({ clip, selection, dispatch }: TabProps) {
  const { stickers } = useCatalogs();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("全部");

  const categories = useMemo(
    () => ["全部", ...Array.from(new Set(stickers.map((a) => a.category)))],
    [stickers],
  );

  const sel = primarySelection(selection);
  const item = sel ? findItem(clip, sel) : undefined;
  const sticker = item && item.kind === "sticker" ? item : undefined;

  const assets = stickers.filter(
    (a) => (category === "全部" || a.category === category) && (!search || a.name.includes(search)),
  );

  return (
    <>
      {sel && sticker && (
        <div className={styles.section}>
          <div className={styles.sectionTitle}>選取的貼圖</div>
          <div className={styles.propBlock}>
            <div className={styles.sliderField}>
              <div className={styles.sliderHead}>
                <span>水平 x</span>
                <b>{sticker.x}</b>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                value={sticker.x}
                onChange={(e) =>
                  dispatch({ type: "setStickerPosition", sel, x: Number(e.target.value), y: sticker.y })
                }
              />
            </div>
            <div className={styles.sliderField}>
              <div className={styles.sliderHead}>
                <span>垂直 y</span>
                <b>{sticker.y}</b>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                value={sticker.y}
                onChange={(e) =>
                  dispatch({ type: "setStickerPosition", sel, x: sticker.x, y: Number(e.target.value) })
                }
              />
            </div>
            <div className={styles.sliderField}>
              <div className={styles.sliderHead}>
                <span>縮放</span>
                <b>{sticker.scale}</b>
              </div>
              <input
                type="range"
                min={40}
                max={150}
                value={sticker.scale}
                onChange={(e) => dispatch({ type: "setStickerScale", sel, scale: Number(e.target.value) })}
              />
            </div>
          </div>
        </div>
      )}

      <div className={styles.section}>
        <div className={styles.sectionTitle}>貼圖素材</div>
        <SearchInput value={search} onChange={setSearch} placeholder="搜尋貼圖" />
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
              <AssetThumb label={a.name} thumbnailUrl={a.thumbnailUrl} selected={sticker?.assetId === a.id} />
            </div>
          ))}
        </div>
        {assets.length === 0 && <div className={styles.empty}>沒有符合的貼圖</div>}
      </div>
    </>
  );
}
