import { useState } from "react";
import type { Streamer } from "../../types";
import { useStreamers } from "../../data/useBrowse";
import { Avatar } from "../../components/Avatar";
import { avatarUrl } from "../../lib/api";
import styles from "./StreamerList.module.css";

type Props = { selectedId: string | null; onSelect: (s: Streamer) => void };

export function StreamerList({ selectedId, onSelect }: Props) {
  const [q, setQ] = useState("");
  const streamers = useStreamers().data;
  const list = streamers.filter(
    (s) => s.name.includes(q) || s.id.includes(q) || s.skills.some((k) => k.includes(q)),
  );

  return (
    <>
      <input
        className={styles.search}
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="搜尋主播 / 標籤"
      />
      <div className={styles.list}>
        {list.map((s) => (
          <button
            key={s.id}
            type="button"
            className={`${styles.card} ${selectedId === s.id ? styles.active : ""}`}
            onClick={() => onSelect(s)}
          >
            <Avatar size={40} src={avatarUrl(s.id)} />
            <div className={styles.meta}>
              <div className={styles.name}>
                {s.name}
                <span className={styles.id}>#{s.id}</span>
              </div>
              <div className={styles.tags}>
                <span className={`${styles.tag} ${s.contract === "簽約" ? styles.tagGold : ""}`}>{s.contract}</span>
                {s.rookie && <span className={`${styles.tag} ${styles.tagGreen}`}>萌新</span>}
                {s.skills.map((k) => (
                  <span key={k} className={styles.tag}>{k}</span>
                ))}
              </div>
            </div>
          </button>
        ))}
      </div>
    </>
  );
}
