import type { Clip, Selection, TextStyle, TrackItem } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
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

/** Which inspector tab a selected item's kind should route to when the selection comes from the
 * timeline or the preview stage: a text item's look is edited in 樣式, not 逐字稿 (逐字稿 is
 * reserved for fixing typos and never auto-switches away from itself — see EditorPage's
 * onSelectText). Sticker/vfx/filter map straight to their own tab. */
export function tabForKind(kind: TrackItem["kind"]): TabId {
  return kind === "text" ? "style" : kind;
}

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

type Props = TabProps & {
  /** Which tab is showing. Controlled by EditorPage so it can route the tab based on where a
   *  selection came from (timeline block, preview drag, or a 逐字稿 row), not just the selected
   *  item's kind. */
  tab: TabId;
  setTab: (tab: TabId) => void;
};

/** The single selected item, when exactly one block is selected (property tabs don't support multi-edit). */
export function primarySelection(selection: Selection[]): Selection | undefined {
  return selection.length === 1 ? selection[0] : undefined;
}

/** Right rail: five asset/property tabs. Which tab is active is controlled by the caller. */
export function InspectorPanel({ clip, selection, playhead, dispatch, onSelect, addTextItem, tab, setTab }: Props) {
  const tabProps: TabProps = { clip, selection, playhead, dispatch, onSelect, addTextItem };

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
