import { useState } from "react";
import { FX_ASSETS, FX_FAMILY_LABEL, STICKER_ASSETS } from "../../../mock";
import styles from "./AssetLibrary.module.css";

export const ASSET_MIME = "application/x-prism-asset";

export type AssetDrag = { kind: "sticker" | "vfx"; id: string };

export function AssetLibrary() {
  const [tab, setTab] = useState<"sticker" | "vfx">("sticker");

  const startDrag = (ev: React.DragEvent, payload: AssetDrag) => {
    ev.dataTransfer.setData(ASSET_MIME, JSON.stringify(payload));
    ev.dataTransfer.effectAllowed = "copy";
  };

  return (
    <div className={styles.wrap}>
      <div className={styles.tabs}>
        <button
          type="button"
          className={`${styles.tab} ${tab === "sticker" ? styles.on : ""}`}
          onClick={() => setTab("sticker")}
        >
          貼圖
        </button>
        <button
          type="button"
          className={`${styles.tab} ${tab === "vfx" ? styles.on : ""}`}
          onClick={() => setTab("vfx")}
        >
          特效字
        </button>
      </div>

      <p className={styles.hint}>拖到下方 {tab === "sticker" ? "sticker" : "VFX"} 軌即可加入</p>

      <div className={styles.grid}>
        {tab === "sticker"
          ? STICKER_ASSETS.map((a) => (
              <div
                key={a.id}
                className={styles.cell}
                draggable
                onDragStart={(ev) => startDrag(ev, { kind: "sticker", id: a.id })}
              >
                <div className={styles.thumb}>🖼</div>
                <div className={styles.label}>{a.name}</div>
                <div className={styles.family}>{a.category}</div>
              </div>
            ))
          : FX_ASSETS.map((a) => (
              <div
                key={a.id}
                className={styles.cell}
                draggable
                onDragStart={(ev) => startDrag(ev, { kind: "vfx", id: a.id })}
              >
                <div className={styles.thumb}>✨</div>
                <div className={styles.label}>{a.name.split("·")[1] ?? a.name}</div>
                <div className={styles.family}>{FX_FAMILY_LABEL[a.family] ?? a.family}</div>
              </div>
            ))}
      </div>
    </div>
  );
}
