import { useCallback, useState, type PointerEvent as ReactPointerEvent } from "react";
import styles from "./Splitter.module.css";

type Props = {
  orientation: "vertical" | "horizontal";
  /** Incremental pixel delta since the previous pointermove; caller owns the size state. */
  onDrag: (deltaPx: number) => void;
  /** Optional extra class for callers that want an always-visible handle/grip. */
  className?: string;
};

/**
 * Drag handle between two panes. Runs its own pointerdown/move/up cycle and
 * swaps `document.body.style.cursor` for the duration of the drag, restoring
 * it on pointerup.
 */
export function Splitter({ orientation, onDrag, className = "" }: Props) {
  const [dragging, setDragging] = useState(false);
  const isVertical = orientation === "vertical";
  const cursor = isVertical ? "col-resize" : "row-resize";

  const onPointerDown = useCallback(
    (e: ReactPointerEvent<HTMLDivElement>) => {
      e.preventDefault();
      setDragging(true);
      document.body.style.cursor = cursor;
      let last = isVertical ? e.clientX : e.clientY;

      const onMove = (ev: PointerEvent) => {
        const pos = isVertical ? ev.clientX : ev.clientY;
        onDrag(pos - last);
        last = pos;
      };
      const onUp = () => {
        setDragging(false);
        document.body.style.cursor = "";
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    },
    [cursor, isVertical, onDrag],
  );

  return (
    <div
      className={`${styles.splitter} ${isVertical ? styles.vertical : styles.horizontal} ${dragging ? styles.dragging : ""} ${className}`}
      onPointerDown={onPointerDown}
      role="separator"
      aria-orientation={orientation}
    />
  );
}
