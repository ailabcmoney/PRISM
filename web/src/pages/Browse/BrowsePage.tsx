import { useState } from "react";
import type { Session, Streamer } from "../../types";
import { useSessions, useClips } from "../../data/useBrowse";
import { StreamerList } from "./StreamerList";
import { SessionList } from "./SessionList";
import { ClipList } from "./ClipList";
import styles from "./BrowsePage.module.css";

export function BrowsePage() {
  const [streamer, setStreamer] = useState<Streamer | null>(null);
  const [session, setSession] = useState<Session | null>(null);

  function selectStreamer(s: Streamer) {
    setStreamer(s);
    setSession(null);
  }

  const sessions = useSessions(streamer?.id ?? null).data;
  const clips = useClips(session?.id ?? null).data;

  return (
    <div className={styles.page}>
      <header className={styles.topbar}>
        <div className={styles.logo}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M3 9.5 20 6l1 4-17 3.5z" />
            <path d="M3 9.5 21 10v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
          </svg>
        </div>
        <div>
          <div className={styles.title}>高光剪輯台</div>
          <div className={styles.subtitle}>選擇主播 · 直播場次 · 備選影片</div>
        </div>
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
          <div className={styles.scroll}>
            {session ? (
              <ClipList clips={clips} />
            ) : (
              <p className={styles.empty}>選一場直播，看 AI 產出的備選影片</p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
