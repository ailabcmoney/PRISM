import { useState } from "react";
import type { Clip, Selection } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import { FilterChips } from "./FilterChips";
import { TextList } from "./TextList";
import { TextStyleForm } from "./TextStyleForm";
import styles from "./InspectorPanel.module.css";

type Props = {
  clip: Clip;
  selection: Selection[];
  onDispatch: (a: EditorAction) => void;
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function InspectorPanel({ clip, selection, onDispatch, onSelect }: Props) {
  const [tab, setTab] = useState<"list" | "style">("list");

  const segSel = selection.find((s) => s.kind === "segment");
  const segment = segSel ? clip.segments.find((s) => s.id === segSel.id) : undefined;

  const textSel = selection.find((s) => s.kind === "text");
  const track = textSel ? clip.textTracks.find((t) => t.items.some((i) => i.id === textSel.id)) : undefined;
  const item = textSel ? track?.items.find((i) => i.id === textSel.id) : undefined;

  return (
    <div className={styles.wrap}>
      <FilterChips clip={clip} segment={segment} onDispatch={onDispatch} />

      <div className={styles.tabs}>
        <button type="button" className={`${styles.tab} ${tab === "list" ? styles.on : ""}`} onClick={() => setTab("list")}>
          清單
        </button>
        <button type="button" className={`${styles.tab} ${tab === "style" ? styles.on : ""}`} onClick={() => setTab("style")}>
          樣式
        </button>
      </div>

      <div className={styles.panel}>
        {tab === "list" ? (
          <TextList clip={clip} selection={selection} onDispatch={onDispatch} onSelect={onSelect} />
        ) : (
          <TextStyleForm item={item} track={track} onDispatch={onDispatch} />
        )}
      </div>
    </div>
  );
}
