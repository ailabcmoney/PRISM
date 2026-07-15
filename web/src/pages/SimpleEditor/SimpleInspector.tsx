import type { Clip, Selection } from "../../types";
import { findItem } from "../Editor/state/derive";
import { QuickStyle } from "../Editor/inspector/style/QuickStyle";
import { useCatalogs } from "../../data/catalogs";
import { AssetThumb } from "../../components/AssetThumb";
import type { EditorAction } from "../Editor/state/editorReducer";
import styles from "./SimpleEditorPage.module.css";

type Props = { clip: Clip; selection: Selection[]; dispatch: (a: EditorAction) => void };

/** Right-side inspector: contextual controls for the single selected block, keyed off its kind. */
export function SimpleInspector({ clip, selection, dispatch }: Props) {
  const { stickers, vfx, filters } = useCatalogs();
  const sel = selection.length === 1 ? selection[0] : undefined;
  const item = sel ? findItem(clip, sel) : undefined;

  if (!sel || !item) return <div className={styles.empty}>點下方軌道的塊來調整</div>;

  if (item.kind === "text") {
    return <QuickStyle trackId={sel.trackId} item={item} dispatch={dispatch} />;
  }

  if (item.kind === "sticker") {
    return (
      <div className={styles.controls}>
        <Slider label="水平 x" value={item.x} min={0} max={100} onChange={(x) => dispatch({ type: "setStickerPosition", sel, x, y: item.y })} />
        <Slider label="垂直 y" value={item.y} min={0} max={100} onChange={(y) => dispatch({ type: "setStickerPosition", sel, x: item.x, y })} />
        <Slider label="縮放" value={item.scale} min={40} max={150} onChange={(scale) => dispatch({ type: "setStickerScale", sel, scale })} />
        <Grid items={stickers} activeId={item.assetId} onPick={(id) => dispatch({ type: "setStickerAsset", sel, assetId: id })} label="換貼圖" />
      </div>
    );
  }

  if (item.kind === "vfx") {
    return (
      <div className={styles.controls}>
        <Slider label="強度" value={item.intensity} min={40} max={150} onChange={(intensity) => dispatch({ type: "setVfxIntensity", sel, intensity })} />
        <Grid items={vfx} activeId={item.effectId} onPick={(id) => dispatch({ type: "setVfxAsset", sel, effectId: id })} label="換特效" />
      </div>
    );
  }

  // filter
  return (
    <div className={styles.controls}>
      <Grid items={filters} activeId={item.filterId} onPick={(id) => dispatch({ type: "setFilterAsset", sel, filterId: id })} label="換濾鏡" />
    </div>
  );
}

function Slider({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  return (
    <label className={styles.slider}>
      <span>{label}<b>{value}</b></span>
      <input type="range" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

function Grid({ items, activeId, onPick, label }: { items: { id: string; name: string; thumbnailUrl?: string }[]; activeId: string; onPick: (id: string) => void; label: string }) {
  return (
    <div className={styles.grid}>
      <div className={styles.gridLabel}>{label}</div>
      <div className={styles.gridInner}>
        {items.map((a) => (
          <button key={a.id} type="button" className={styles.gridCell} onClick={() => onPick(a.id)}>
            <AssetThumb label={a.name} thumbnailUrl={a.thumbnailUrl} selected={a.id === activeId} />
          </button>
        ))}
      </div>
    </div>
  );
}
