import { useState } from "react";
import type { ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { findClip, findSession } from "../../mock";
import { PreviewStage } from "../Editor/PreviewStage";
import styles from "./ExportPage.module.css";

/** Platform marks are drawn as monochrome SVG glyphs (no brand images / emoji). */
const PLATFORMS: { id: string; label: string; icon: ReactNode }[] = [
  {
    id: "instagram",
    label: "Instagram",
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden>
        <rect x="3" y="3" width="18" height="18" rx="5" />
        <circle cx="12" cy="12" r="4" />
        <circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
  {
    id: "facebook",
    label: "Facebook",
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden>
        <path d="M14.5 8.5h-1.2c-.9 0-1.3.5-1.3 1.3V12H15l-.5 3h-2.5v6M15 3h-1.5C11 3 9.5 4.6 9.5 7v5" />
      </svg>
    ),
  },
  {
    id: "threads",
    label: "Threads",
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d="M12 21c-4.5 0-7-3.2-7-9s2.6-9 7-9c3.3 0 5.3 1.7 6 4" />
        <path d="M9.5 13.5c0-1.8 1.4-3 3.2-3 2 0 3.3 1.3 3.3 3.4 0 2-1.4 3.1-3.3 3.1-1.6 0-2.4-.9-2.4-2 0-1.2 1-1.9 2.4-1.9 2.4 0 3.8 1.6 3.8 3.9" />
      </svg>
    ),
  },
  {
    id: "youtube",
    label: "YouTube Shorts",
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden>
        <rect x="2.5" y="6" width="19" height="12" rx="4" />
        <path d="M10.5 9.2l4.2 2.8-4.2 2.8z" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
];

const MOCK_COPY =
  "這什麼超巨額抖內啦？！全場都驚呆了\n週五深夜雜談抽獎場，抖內暴衝的名場面全收錄。追蹤開通知，精華不錯過！\n#直播精華 #抖內暴衝 #深夜雜談";

export function ExportPage() {
  const { sessionId, clipId } = useParams();
  const navigate = useNavigate();
  const session = sessionId ? findSession(sessionId) : undefined;
  const clip = clipId ? findClip(clipId) : undefined;

  const [platforms, setPlatforms] = useState<string[]>([]);
  // TODO(api): copy generation — placeholder mock copy until the backend contract lands
  const [copy, setCopy] = useState(MOCK_COPY);

  if (!clip || !session) {
    return <div className={styles.missing}>找不到這支備選片。<Link to="/">回入口頁</Link></div>;
  }

  const toggle = (id: string) =>
    setPlatforms((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <div className={styles.page}>
      <header className={styles.bar}>
        <button type="button" className={styles.btn} onClick={() => navigate(-1)}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M15 18l-6-6 6-6" />
          </svg>
          返回編輯
        </button>
        <div className={styles.title}>輸出 · {clip.title}</div>
      </header>

      <div className={styles.body}>
        <section className={styles.previewCol}>
          <div className={styles.stageWrap}>
            <PreviewStage clip={clip} playhead={0} className={styles.stage} />
            {/* TODO(api): render pipeline — this overlay stands in for the rendered 9:16 output */}
            <div className={styles.rendering}>
              <span className={styles.spinner} />
              渲染中…（後端尚未接上）
            </div>
          </div>
          {/* TODO(api): download — needs the rendered file from the render pipeline */}
          <button type="button" className={styles.btn} disabled>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
              <path d="M12 3v12m0 0l-4-4m4 4l4-4M5 21h14" />
            </svg>
            下載到本地
          </button>
        </section>

        <section className={styles.publishCol}>
          <div className={styles.sectionTitle}>發布平台</div>
          <div className={styles.platforms}>
            {PLATFORMS.map((p) => (
              <button
                key={p.id}
                type="button"
                title={p.label}
                aria-pressed={platforms.includes(p.id)}
                className={`${styles.platform} ${platforms.includes(p.id) ? styles.on : ""}`}
                onClick={() => toggle(p.id)}
              >
                {p.icon}
              </button>
            ))}
          </div>

          <div className={styles.sectionTitle}>
            AI 文案<span className={styles.badge}>AI 生成</span>
            {/* TODO(api): regenerate copy — placeholder, no backend yet */}
            <button type="button" className={styles.linkBtn} disabled>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d="M4 4v5h5M20 20v-5h-5" />
                <path d="M19 9a8 8 0 0 0-14-3M5 15a8 8 0 0 0 14 3" />
              </svg>
              重新生成
            </button>
          </div>
          <textarea className={styles.textarea} rows={6} value={copy} onChange={(e) => setCopy(e.target.value)} placeholder="貼文文案" />

          {/* TODO(api): publish — no backend; button is a placeholder */}
          <button type="button" className={styles.primaryBtn} disabled>發布（後端尚未提供）</button>
        </section>
      </div>
    </div>
  );
}
