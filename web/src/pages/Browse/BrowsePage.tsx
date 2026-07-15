import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type { Session, Streamer } from "../../types";
import { useSessions, useClips } from "../../data/useBrowse";
import { logout } from "../../auth/auth";
import { StreamerList } from "./StreamerList";
import { SessionList } from "./SessionList";
import { ClipList } from "./ClipList";
import { SourceDrawer } from "./SourceDrawer";
import { FullStreamModal } from "./FullStreamModal";
import styles from "./BrowsePage.module.css";

export function BrowsePage() {
  const navigate = useNavigate();
  const [streamer, setStreamer] = useState<Streamer | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [viewer, setViewer] = useState<"transcript" | "comments" | "stream" | null>(null);

  function selectStreamer(s: Streamer) {
    setStreamer(s);
    setSession(null);
  }

  const sessions = useSessions(streamer?.id ?? null).data;
  const clips = useClips(session?.id ?? null).data;

  return (
    <div className={styles.page}>
      <header className={styles.topbar}>
        <div className={styles.brand}>
          <span className={styles.brandIcon} aria-hidden>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 4 4 19h16z" />
              <path d="M3 13h5" />
              <path d="M13.6 13.4l6.8-1.8" />
              <path d="M13.9 14.3h6.6" />
              <path d="M13.6 15.2l6.8 1.8" />
            </svg>
          </span>
          <span className={styles.title}>PRISM・影音管理</span>
        </div>
        <button
          type="button"
          className={styles.logout}
          title="登出"
          onClick={() => { logout(); navigate("/login", { replace: true }); }}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3" />
          </svg>
        </button>
      </header>

      <div className={styles.cols}>
        <aside className={styles.colStreamers}>
          <div className={styles.colHead}>主播</div>
          <div className={styles.scroll}>
            <StreamerList selectedId={streamer?.id ?? null} onSelect={selectStreamer} />
          </div>
        </aside>

        <aside className={styles.colSessions}>
          <div className={styles.colHead}>直播原檔</div>
          <div className={styles.scroll}>
            {streamer ? (
              <SessionList sessions={sessions} selectedId={session?.id ?? null} onSelect={setSession} />
            ) : (
              <p className={styles.empty}>先在左側選一位主播</p>
            )}
          </div>
        </aside>

        <section className={styles.colClips}>
          <div className={styles.colHead}>備選影片</div>
          <div className={styles.sourceBar}>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("transcript")}>查看逐字稿</button>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("comments")}>查看留言紀錄</button>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("stream")}>查看完整直播</button>
          </div>
          <div className={styles.scroll}>
            {session ? (
              <ClipList clips={clips} />
            ) : (
              <p className={styles.empty}>選一場直播，看 AI 產出的備選影片</p>
            )}
          </div>
        </section>
      </div>

      {viewer && session && viewer !== "stream" && (
        <SourceDrawer kind={viewer} session={session} onClose={() => setViewer(null)} />
      )}
      {viewer === "stream" && session && (
        <FullStreamModal session={session} onClose={() => setViewer(null)} />
      )}
    </div>
  );
}
