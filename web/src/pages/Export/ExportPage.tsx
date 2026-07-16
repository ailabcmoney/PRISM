import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import type { Clip, Session } from "../../types";
import { getJSON, videoUrl } from "../../lib/api";
import { useClipCopy } from "../../data/useClipCopy";
import { useRenderExport } from "../../data/useRenderExport";
import { PreviewStage } from "../Editor/PreviewStage";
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
      <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
        <path d="M12.186 24h-.007c-3.581-.024-6.334-1.205-8.184-3.509C2.35 18.44 1.5 15.586 1.472 12.01v-.017c.03-3.579.879-6.43 2.525-8.482C5.845 1.205 8.6.024 12.18 0h.014c2.746.02 5.043.725 6.826 2.098 1.677 1.29 2.858 3.13 3.509 5.467l-2.04.569c-1.104-3.96-3.898-5.984-8.304-6.015-2.91.022-5.11.936-6.54 2.717C4.307 6.504 3.616 8.914 3.589 12c.027 3.086.718 5.496 2.057 7.164 1.43 1.783 3.631 2.698 6.54 2.717 2.623-.02 4.358-.631 5.8-2.045 1.647-1.613 1.618-3.593 1.09-4.798-.31-.71-.873-1.3-1.634-1.75-.192 1.352-.622 2.446-1.284 3.272-.886 1.102-2.14 1.704-3.73 1.79-1.202.065-2.361-.218-3.259-.801-1.063-.689-1.685-1.74-1.752-2.964-.065-1.19.408-2.285 1.33-3.082.88-.76 2.119-1.207 3.583-1.291a13.853 13.853 0 0 1 3.02.142c-.126-.742-.375-1.332-.75-1.757-.513-.586-1.308-.883-2.359-.89h-.029c-.844 0-1.992.232-2.721 1.32L7.734 7.847c.98-1.454 2.568-2.256 4.478-2.256h.044c3.194.02 5.097 1.975 5.287 5.388.108.046.216.094.321.142 1.49.7 2.58 1.761 3.154 3.07.797 1.82.871 4.79-1.548 7.158-1.85 1.81-4.094 2.628-7.277 2.65Zm1.003-11.69c-.242 0-.487.007-.739.021-1.836.103-2.98.946-2.916 2.143.067 1.256 1.452 1.839 2.784 1.767 1.224-.065 2.818-.543 3.086-3.71a10.5 10.5 0 0 0-2.215-.221z" />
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
  {
    id: "tiktok",
    label: "TikTok",
    icon: (
      <svg width="20" height="20" viewBox="-4 -3 32 32" fill="currentColor" aria-hidden>
        <path d="M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z" />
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
  // The rendered mp4 only exists after a render; GET /clips/{id}/video 404s until then. Show the
  // composed PreviewStage as a fallback when the video fails to load, and retry (remount via the
  // key below) once an in-page render finishes so the now-existing file gets played.
  const [videoOk, setVideoOk] = useState(true);
  useEffect(() => {
    if (status.phase === "done") setVideoOk(true);
  }, [status.phase]);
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
            {videoOk ? (
              <video
                key={status.phase}
                className={styles.stage}
                src={videoUrl(clip.id)}
                controls
                playsInline
                onError={() => setVideoOk(false)}
              />
            ) : (
              <PreviewStage clip={clip} playhead={0} className={styles.stage} />
            )}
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
