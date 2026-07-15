import { useEffect, useState } from "react";
import type { Clip, Selection, TextStyle } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import { findItem } from "../state/derive";
import { TextTab } from "./TextTab";
import { StyleTab } from "./StyleTab";
import { StickerTab } from "./StickerTab";
import { FilterTab } from "./FilterTab";
import { VfxTab } from "./VfxTab";
import styles from "./InspectorPanel.module.css";

export type TabId = "text" | "style" | "sticker" | "filter" | "vfx";

const TABS: { id: TabId; label: string }[] = [
  { id: "text", label: "逐字稿" },
  { id: "style", label: "樣式" },
  { id: "sticker", label: "貼圖" },
  { id: "filter", label: "濾鏡" },
  { id: "vfx", label: "特效" },
];

/** Common props every *Tab.tsx receives — the whole right rail shares one slice of editor state. */
export type TabProps = {
  clip: Clip;
  selection: Selection[];
  playhead: number;
  dispatch: (a: EditorAction) => void;
  /** `jumpToSec`, when given, also moves the playhead there — pass the item's `start` so the
   *  playhead follows the newly selected block. */
  onSelect: (sel: Selection[], additive: boolean, jumpToSec?: number) => void;
  /** Add a text item at `start` (creating a text track if needed) and select it. `style` overrides
   *  the reducer's defaults. Used by 樣式's "新增文字". */
  addTextItem: (text: string, start: number, style?: Partial<TextStyle>) => void;
};

type Props = TabProps;

/** The single selected item, when exactly one block is selected (property tabs don't support multi-edit). */
export function primarySelection(selection: Selection[]): Selection | undefined {
  return selection.length === 1 ? selection[0] : undefined;
}

/**
 * Right rail: five asset/property tabs. Selection changes auto-switch to the tab that matches
 * the newly selected item's kind (text/sticker/vfx/filter); the 樣式 tab is manual-only since a
 * selected text item shows in 逐字稿, not 樣式.
 */
export function InspectorPanel({ clip, selection, playhead, dispatch, onSelect, addTextItem }: Props) {
  const [tab, setTab] = useState<TabId>("text");

  const sel = primarySelection(selection);
  const item = sel ? findItem(clip, sel) : undefined;
  const itemKind = item?.kind;

  useEffect(() => {
    if (!sel || !itemKind) return;
    if (itemKind === "text") setTab("text");
    else if (itemKind === "sticker") setTab("sticker");
    else if (itemKind === "vfx") setTab("vfx");
    else if (itemKind === "filter") setTab("filter");
  }, [sel?.trackId, sel?.itemId, itemKind]);

  const tabProps: Props = { clip, selection, playhead, dispatch, onSelect, addTextItem };

  return (
    <div className={styles.panel}>
      <nav className={styles.nav}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`${styles.navTab} ${tab === t.id ? styles.on : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>
      <div className={styles.body}>
        {tab === "text" && <TextTab {...tabProps} />}
        {tab === "style" && <StyleTab {...tabProps} />}
        {tab === "sticker" && <StickerTab {...tabProps} />}
        {tab === "filter" && <FilterTab {...tabProps} />}
        {tab === "vfx" && <VfxTab {...tabProps} />}
      </div>
    </div>
  );
}
