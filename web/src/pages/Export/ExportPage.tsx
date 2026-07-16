import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import type { Clip, Session } from "../../types";
import { getJSON, videoUrl } from "../../lib/api";
import { useClipCopy } from "../../data/useClipCopy";
import { useRenderExport } from "../../data/useRenderExport";
import { PublishSuccessModal } from "./PublishSuccessModal";
import styles from "./ExportPage.module.css";

/** Platform marks are drawn as monochrome SVG glyphs (no brand images / emoji). */
const PLATFORMS: { id: string; label: string; icon: ReactNode }[] = [
  {
    id: "instagram",
    label: "Instagram",
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <rect x="2.5" y="2.5" width="19" height="19" rx="5.5" />
        <circle cx="12" cy="12" r="4.2" />
        <circle cx="17.2" cy="6.8" r="1.1" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
  {
    id: "facebook",
    label: "Facebook",
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
        <path d="M15.4 8.4h-2V7c0-.7.2-1.1 1.2-1.1h1.7V3.2C15.9 3.1 15 3 14 3c-2.2 0-3.6 1.3-3.6 3.7v1.7H8.3V11h2.1v8.8h2.9V11h2.1z" />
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

const DOWNLOAD_LABEL: Record<string, string> = {
  idle: "輸出並下載",
  saving: "儲存中…",
  rendering: "輸出中…",
  done: "下載完成",
  error: "輸出失敗，請重試",
};

export function ExportPage() {
  const { sessionId, clipId } = useParams();
  const [clip, setClip] = useState<Clip | undefined>(undefined);
  const [session, setSession] = useState<Session | undefined>(undefined);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!sessionId || !clipId) return;
    let alive = true;
    setLoading(true);
    Promise.all([
      getJSON<Clip[]>(`/api/sessions/${sessionId}/clips`),
      getJSON<Session>(`/api/sessions/${sessionId}`),
    ])
      .then(([clips, ses]) => {
        if (!alive) return;
        setClip(clips.find((c) => c.id === clipId));
        setSession(ses);
        setLoading(false);
      })
      .catch(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [sessionId, clipId]);

  if (loading) {
    return <div className={styles.missing}>載入中…</div>;
  }
  if (!clip || !session) {
    return <div className={styles.missing}>找不到這支備選片。<Link to="/">回入口頁</Link></div>;
  }
  return <ExportView clip={clip} />;
}

function ExportView({ clip }: { clip: Clip }) {
  const navigate = useNavigate();
  const { exportClip, status } = useRenderExport();
  const [platforms, setPlatforms] = useState<string[]>([]);
  const [publishState, setPublishState] = useState<"idle" | "publishing" | "done">("idle");
  const { copy, setCopy, regenerate, phase: copyPhase, saveFailed } = useClipCopy(clip.id, platforms);
  const copyBusy = copyPhase === "loading" || copyPhase === "generating";

  const rendering = status.phase === "saving" || status.phase === "rendering";
  const toggle = (id: string) =>
    setPlatforms((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  function onPublish() {
    if (!platforms.length || publishState === "publishing") return;
    setPublishState("publishing");
    // Mock publish: run a short animation, then show the success modal (no backend publish exists).
    window.setTimeout(() => setPublishState("done"), 3500);
  }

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
            <video className={styles.stage} src={videoUrl(clip.id)} controls playsInline />
            {rendering && (
              <div className={styles.rendering}>
                <span className={styles.spinner} />
                {status.message}
              </div>
            )}
          </div>
          <button
            type="button"
            className={styles.btn}
            disabled={rendering}
            onClick={() => exportClip(clip)}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
              <path d="M12 3v12m0 0l-4-4m4 4l4-4M5 21h14" />
            </svg>
            {DOWNLOAD_LABEL[status.phase] ?? "輸出並下載"}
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
            <button
              type="button"
              className={styles.linkBtn}
              disabled={copyBusy}
              onClick={() => void regenerate()}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d="M4 4v5h5M20 20v-5h-5" />
                <path d="M19 9a8 8 0 0 0-14-3M5 15a8 8 0 0 0 14 3" />
              </svg>
              {copyPhase === "generating" ? "生成中…" : "重新生成"}
            </button>
          </div>
          <textarea
            className={styles.textarea}
            rows={6}
            value={copy}
            disabled={copyBusy}
            onChange={(e) => setCopy(e.target.value)}
            placeholder={
              copyPhase === "generating"
                ? "AI 文案生成中…"
                : copyPhase === "error"
                  ? "生成失敗，請按重新生成再試"
                  : "貼文文案"
            }
          />
          {saveFailed && <div className={styles.hint}>文案存檔失敗，繼續編輯會再重試</div>}

          <button
            type="button"
            className={styles.primaryBtn}
            disabled={!platforms.length || publishState === "publishing"}
            onClick={onPublish}
          >
            {publishState === "publishing" ? <span className={styles.spinner} /> : null}
            {publishState === "publishing" ? "發布中…" : "發布"}
          </button>
        </section>
      </div>
      {publishState === "done" && (
        <PublishSuccessModal
          platforms={PLATFORMS.filter((p) => platforms.includes(p.id))}
          onClose={() => setPublishState("idle")}
        />
      )}
    </div>
  );
}
