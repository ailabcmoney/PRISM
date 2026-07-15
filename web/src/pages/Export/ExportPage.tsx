import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { findClip, findSession } from "../../mock";
import { PreviewStage } from "../Editor/PreviewStage";
import styles from "./ExportPage.module.css";

const PLATFORMS = [
  { id: "instagram", label: "Instagram" },
  { id: "facebook", label: "Facebook" },
  { id: "threads", label: "Threads" },
  { id: "youtube", label: "YouTube Shorts" },
];

export function ExportPage() {
  const { sessionId, clipId } = useParams();
  const navigate = useNavigate();
  const session = sessionId ? findSession(sessionId) : undefined;
  const clip = clipId ? findClip(clipId) : undefined;

  const [platforms, setPlatforms] = useState<string[]>(["instagram"]);
  // TODO(api): copy generation — placeholder mock copy until the backend contract lands
  const [title, setTitle] = useState("這什麼超巨額抖內啦？！全場都驚呆了");
  const [body, setBody] = useState("週五深夜雜談抽獎場，抖內暴衝的名場面全收錄。追蹤開通知，精華不錯過！");

  if (!clip || !session) {
    return <div className={styles.missing}>找不到這支備選片。<Link to="/">回入口頁</Link></div>;
  }

  const toggle = (id: string) =>
    setPlatforms((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <div className={styles.page}>
      <header className={styles.bar}>
        <button type="button" className={styles.back} onClick={() => navigate(-1)}>‹ 返回編輯</button>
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
        </section>

        <section className={styles.publishCol}>
          <div className={styles.sectionTitle}>發布平台</div>
          <div className={styles.platforms}>
            {PLATFORMS.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`${styles.platform} ${platforms.includes(p.id) ? styles.on : ""}`}
                onClick={() => toggle(p.id)}
              >
                {p.label}
              </button>
            ))}
          </div>

          <div className={styles.sectionTitle}>AI 文案<span className={styles.badge}>AI 生成</span></div>
          <input className={styles.input} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="標題" />
          <textarea className={styles.textarea} rows={4} value={body} onChange={(e) => setBody(e.target.value)} placeholder="內文" />

          {/* TODO(api): publish — no backend; button is a placeholder */}
          <button type="button" className={styles.publishBtn} disabled>發布（後端尚未提供）</button>
        </section>
      </div>
    </div>
  );
}
