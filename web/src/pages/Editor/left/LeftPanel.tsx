import { useEffect, useRef, useState } from "react";
import type { Clip } from "../../../types";
import { totalDur } from "../state/derive";
import { fmtClock } from "../../../lib/format";
import styles from "./LeftPanel.module.css";

const WAIT_MS = 3000;

type Props = {
  clips: Clip[];
  clipId: string;
  onSelectClip: (id: string) => void;
};

export function LeftPanel({ clips, clipId, onSelectClip }: Props) {
  const [prompt, setPrompt] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [showUnavailable, setShowUnavailable] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout>>();

  useEffect(() => () => clearTimeout(timerRef.current), []);

  function handleRecut() {
    // TODO(api): POST /api/clips/{id}/recut { prompt } — contract not defined yet; this button is a placeholder
    setWaiting(true);
    setShowUnavailable(false);
    timerRef.current = setTimeout(() => {
      setWaiting(false);
      setShowUnavailable(true);
    }, WAIT_MS);
  }

  return (
    <div className={styles.panel}>
      <div className={styles.list}>
        <div className={styles.head}>備選影片</div>
        <div className={styles.items}>
          {clips.map((c) => {
            const dur = totalDur(c);
            const on = c.id === clipId;
            return (
              <button
                key={c.id}
                type="button"
                className={`${styles.card} ${on ? styles.on : ""}`}
                onClick={() => onSelectClip(c.id)}
              >
                <span className={styles.dot}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                    <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
                  </svg>
                </span>
                <span className={styles.meta}>
                  <span className={styles.name}>{c.title}</span>
                  <span className={styles.sub}>
                    {c.segments.length} 段 · 約 {fmtClock(dur)}
                  </span>
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className={styles.recut}>
        <div className={styles.head}>AI 重新剪輯</div>
        <textarea
          className={styles.prompt}
          rows={4}
          placeholder="描述你想要的剪法，例如：多留抖內爆點、節奏再快一點"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
        />
        <button type="button" className={styles.recutBtn} disabled={waiting} onClick={handleRecut}>
          {waiting ? "等待後端…" : "AI 重新剪輯"}
        </button>
        {showUnavailable && <div className={styles.hint}>後端尚未提供重新剪輯的 API</div>}
      </div>
    </div>
  );
}
