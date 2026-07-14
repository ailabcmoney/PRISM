import { useEffect } from "react";

type Args = {
  onUndo: () => void;
  onRedo: () => void;
  onDelete: () => void;
  onTogglePlay: () => void;
};

/** Editor-wide keys. Ignored while typing in an input/select/textarea. */
export function useShortcuts({ onUndo, onRedo, onDelete, onTogglePlay }: Args) {
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      const el = ev.target as HTMLElement | null;
      const tag = el?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el?.isContentEditable) return;

      const meta = ev.metaKey || ev.ctrlKey;
      if (meta && ev.key.toLowerCase() === "z") {
        ev.preventDefault();
        if (ev.shiftKey) onRedo();
        else onUndo();
        return;
      }
      if (ev.key === "Delete" || ev.key === "Backspace") {
        ev.preventDefault();
        onDelete();
        return;
      }
      if (ev.code === "Space") {
        ev.preventDefault();
        onTogglePlay();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onUndo, onRedo, onDelete, onTogglePlay]);
}
