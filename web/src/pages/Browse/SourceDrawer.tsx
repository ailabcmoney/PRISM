import { useEffect } from "react";
import { createPortal } from "react-dom";
import type { Session } from "../../types";
import { fmtClock } from "../../lib/format";
import { useComments, useTranscript } from "../../data/useSourceViews";
import styles from "./SourceDrawer.module.css";

type Props = { kind: "transcript" | "comments"; session: Session; onClose: () => void };

export function SourceDrawer({ kind, session, onClose }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const transcript = useTranscript(session.id);
  const comments = useComments(session.id);

  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <aside className={styles.drawer} onClick={(e) => e.stopPropagation()}>
        <div className={styles.head}>
          <span>{kind === "transcript" ? "逐字稿" : "留言紀錄"} · {session.title}</span>
          <button type="button" className={styles.close} onClick={onClose}>✕</button>
        </div>
        <div className={styles.body}>
          {kind === "transcript"
            ? transcript.map((s, i) => (
                <div key={i} className={styles.row}>
                  <span className={styles.time}>{fmtClock(s.start)}</span>
                  <span className={styles.text}>{s.text}</span>
                </div>
              ))
            : comments.map((c, i) => (
                <div key={i} className={styles.row}>
                  <span className={styles.time}>{fmtClock(c.t)}</span>
                  <span className={styles.user}>{c.user}</span>
                  <span className={styles.text}>
                    {c.text}{c.type === "gift" && c.value ? `（${c.value}）` : ""}
                  </span>
                </div>
              ))}
        </div>
      </aside>
    </div>,
    document.body,
  );
}
