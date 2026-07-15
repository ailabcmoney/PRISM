import { useEffect, useRef, useState } from "react";
import type { Clip } from "../../../types";
import { AI_TEMPLATES } from "../../../mock";
import { AssetThumb } from "../../../components/AssetThumb";
import { totalDur } from "../state/derive";
import { fmtClock } from "../../../lib/format";
import styles from "./LeftPanel.module.css";

const WAIT_MS = 3000;

type Props = {
  clips: Clip[];
  clipId: string;
  onSelectClip: (id: string) => void;
};

type TabId = "clips" | "ai";

const TABS: { id: TabId; label: string }[] = [
  { id: "clips", label: "備選片段" },
  { id: "ai", label: "AI 模版" },
];

export function LeftPanel({ clips, clipId, onSelectClip }: Props) {
  const [tab, setTab] = useState<TabId>("clips");
  const [templateId, setTemplateId] = useState<string | null>(null);
  const [pending, setPending] = useState<"" | "more" | "recut">("");
  const [unavailable, setUnavailable] = useState("");
  const timerRef = useRef<ReturnType<typeof setTimeout>>();

  useEffect(() => () => clearTimeout(timerRef.current), []);

  function runPlaceholder(which: "more" | "recut", msg: string) {
    setPending(which);
    setUnavailable("");
    timerRef.current = setTimeout(() => {
      setPending("");
      setUnavailable(msg);
    }, WAIT_MS);
  }

  return (
    <div className={styles.panel}>
      <div className={styles.tabs}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`${styles.tab} ${tab === t.id ? styles.on : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className={styles.tabBody}>
        {tab === "clips" && (
          <div className={styles.list}>
            <div className={styles.head}>備選片段</div>
            <div className={styles.items}>
              {clips.map((c) => {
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
                      <span className={styles.sub}>{c.segments.length} 段 · 約 {fmtClock(totalDur(c))}</span>
                    </span>
                  </button>
                );
              })}
            </div>
            {/* TODO(api): POST /api/clips/{id}/generate-more — placeholder, no backend yet */}
            <div className={styles.actions}>
              <button
                type="button"
                className={styles.ghostBtn}
                disabled={pending === "more"}
                onClick={() => runPlaceholder("more", "後端尚未提供生成片段的 API")}
              >
                {pending === "more" ? "等待後端…" : "生成更多片段"}
              </button>
              {unavailable && pending !== "recut" && <div className={styles.hint}>{unavailable}</div>}
            </div>
          </div>
        )}

        {tab === "ai" && (
          <div className={styles.actions}>
            <div className={styles.head}>AI 模版</div>
            <div className={styles.templates}>
              {AI_TEMPLATES.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`${styles.tpl} ${templateId === t.id ? styles.tplOn : ""}`}
                  title={t.desc}
                  onClick={() => setTemplateId(t.id)}
                >
                  <AssetThumb label={t.name} selected={templateId === t.id} />
                </button>
              ))}
            </div>

            {/* TODO(api): POST /api/clips/{id}/recut { templateId } — placeholder, no backend yet */}
            <button
              type="button"
              className={styles.primaryBtn}
              disabled={!templateId || pending === "recut"}
              onClick={() => runPlaceholder("recut", "後端尚未提供重新編輯的 API")}
            >
              {pending === "recut" ? "等待後端…" : "AI 重新編輯"}
            </button>

            {unavailable && pending !== "more" && <div className={styles.hint}>{unavailable}</div>}
          </div>
        )}
      </div>
    </div>
  );
}
