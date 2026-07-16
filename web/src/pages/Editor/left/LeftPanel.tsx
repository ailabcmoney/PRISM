import { useEffect, useRef, useState } from "react";
import type { Clip } from "../../../types";
import {
  activeAngles,
  getAiTemplates,
  suggestAngles,
  generateAngle,
  restyleClip,
  getJSON,
  type AiTemplateMeta,
  type AngleSuggestion,
} from "../../../lib/api";
import { AssetThumb } from "../../../components/AssetThumb";
import { totalDur } from "../state/derive";
import { fmtClock } from "../../../lib/format";
import styles from "./LeftPanel.module.css";

const POLL_MS = 1500;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

type Props = {
  sessionId: string;
  clips: Clip[];
  clipId: string;
  clip: Clip;
  onSelectClip: (id: string) => void;
  applyClip: (clip: Clip) => void;
  refreshClips: () => Promise<void>;
};

type TabId = "clips" | "ai";

const TABS: { id: TabId; label: string }[] = [
  { id: "clips", label: "備選片段" },
  { id: "ai", label: "AI 模版" },
];

/** 每張切角提案卡的生成狀態。done 的卡會從提案區移除（片子進了備選清單）；failed 留在原位顯示原因。
 * note/pct 來自 job 的 detail/progress——後端每個階段都會回報（導演選段→審片→render…）。 */
type AngleState = { phase: "generating" | "done" | "failed"; note?: string; pct?: number };

export function LeftPanel({ sessionId, clips, clipId, clip, onSelectClip, applyClip, refreshClips }: Props) {
  const [tab, setTab] = useState<TabId>("clips");
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  // ── 切角提案（備選片段 tab）──
  const [proposals, setProposals] = useState<AngleSuggestion[]>([]);
  const [suggesting, setSuggesting] = useState(false);
  const [angleStates, setAngleStates] = useState<Record<string, AngleState>>({});
  const [clipsNote, setClipsNote] = useState("");
  const seenNames = useRef<string[]>([]);
  // Custom-script generation: reveals a textarea. TODO(api): POST this script to a backend
  // clip-generation endpoint once it exists — no backend yet, so submitting is a UI placeholder.
  const [showScript, setShowScript] = useState(false);
  const [customScript, setCustomScript] = useState("");

  // ── AI 模版 tab ──
  const [templates, setTemplates] = useState<AiTemplateMeta[]>([]);
  const [templateId, setTemplateId] = useState<string | null>(null);
  const [restyling, setRestyling] = useState(false);
  const [aiNote, setAiNote] = useState("");
  // 縮圖載入失敗的模板退回文字方塊（永不破圖）
  const [brokenThumbs, setBrokenThumbs] = useState<Set<string>>(new Set());

  useEffect(() => {
    getAiTemplates()
      .then((t) => alive.current && setTemplates(t))
      .catch(() => alive.current && setAiNote("模板清單載入失敗"));
  }, []);

  // 頁面載入時恢復「還在排隊/生成中」的切角卡——job 是持久的，離開頁面不會消失，
  // 只是之前的前端 state 沒了。payload 裡就是切角 metadata，接回輪詢即可。
  useEffect(() => {
    let cancelled = false;
    activeAngles(sessionId)
      .then(({ jobs }) => {
        if (cancelled || !alive.current || !jobs.length) return;
        seenNames.current = [...seenNames.current, ...jobs.map((j) => j.angle.name)];
        setProposals(jobs.map((j) => j.angle));
        setAngleStates(
          Object.fromEntries(
            jobs.map((j) => [
              j.angle.id,
              {
                phase: "generating" as const,
                note: j.status === "queued" ? "排隊中…" : j.detail || "生成中…",
                pct: Math.round((j.progress ?? 0) * 100),
              },
            ]),
          ),
        );
        jobs.forEach((j) => void pollJob(j.angle, j.jobId));
      })
      .catch(() => {}); // 恢復失敗不擋頁面（下一次按按鈕照常運作）
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  // 按一次 = 提案 3 個切角並「全部直接開始生成」。卡片是進度卡不是選項卡；
  // worker 一次跑一支 job，三支會依序完成（卡片一張一張亮）。
  async function onSuggest() {
    setSuggesting(true);
    setClipsNote("");
    try {
      const { angles } = await suggestAngles(sessionId, seenNames.current);
      if (!alive.current) return;
      seenNames.current = [...seenNames.current, ...angles.map((a) => a.name)];
      setProposals(angles);
      setAngleStates(Object.fromEntries(angles.map((a) => [a.id, { phase: "generating" as const }])));
      angles.forEach((a) => void generateOne(a));
    } catch (e) {
      console.error(e);
      if (alive.current) setClipsNote("切角提案失敗（處理完成後才可提案），請重試");
    } finally {
      if (alive.current) setSuggesting(false);
    }
  }

  async function generateOne(a: AngleSuggestion) {
    try {
      const { jobId } = await generateAngle(sessionId, a);
      await pollJob(a, jobId);
    } catch (e) {
      console.error(e);
      if (alive.current) {
        setAngleStates((s) => ({ ...s, [a.id]: { phase: "failed", note: "生成失敗，請重試" } }));
      }
    }
  }

  async function pollJob(a: AngleSuggestion, jobId: string) {
    try {
      for (;;) {
        const job = await getJSON<{ status: string; warnings: string[]; progress: number; detail: string }>(
          `/api/jobs/${jobId}`,
        );
        if (!alive.current) return;
        if (job.status === "done") {
          const blocked = job.warnings.find((w) => w.includes("未產出新片"));
          if (blocked) {
            setAngleStates((s) => ({ ...s, [a.id]: { phase: "failed", note: blocked } }));
          } else {
            await refreshClips();
            if (!alive.current) return;
            setProposals((p) => p.filter((x) => x.id !== a.id));
            setAngleStates((s) => ({ ...s, [a.id]: { phase: "done" } }));
            setClipsNote(`「${a.name}」已加入備選片段`);
          }
          return;
        }
        if (job.status === "error") {
          setAngleStates((s) => ({ ...s, [a.id]: { phase: "failed", note: "生成失敗，請重試" } }));
          return;
        }
        setAngleStates((s) => ({
          ...s,
          [a.id]: {
            phase: "generating",
            note: job.status === "queued" ? "排隊中…" : job.detail || "生成中…",
            pct: Math.round((job.progress ?? 0) * 100),
          },
        }));
        await sleep(POLL_MS);
      }
    } catch (e) {
      console.error(e);
      if (alive.current) {
        setAngleStates((s) => ({ ...s, [a.id]: { phase: "failed", note: "生成失敗，請重試" } }));
      }
    }
  }

  async function onRestyle() {
    if (!templateId) return;
    setRestyling(true);
    setAiNote("");
    try {
      const { clip: styled } = await restyleClip(clip.id, templateId, clip);
      if (!alive.current) return;
      applyClip(styled);
      setAiNote("已套用，Cmd+Z 可復原");
    } catch (e) {
      console.error(e);
      if (alive.current) setAiNote("套用失敗，請重試");
    } finally {
      if (alive.current) setRestyling(false);
    }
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
            <div className={styles.scroll}>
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

            {proposals.length > 0 && (
              <div className={styles.items}>
                <div className={styles.head}>切角生成中</div>
                {proposals.map((a) => {
                  const st = angleStates[a.id];
                  return (
                    <div key={a.id} className={styles.angleCard} title={`模板：${a.templateName}`}>
                      <span className={styles.angleName}>{a.name}</span>
                      <span className={styles.angleBrief}>{a.brief}</span>
                      <span className={styles.angleTpl}>
                        {st?.phase === "failed"
                          ? st.note
                          : `${a.templateName} · ${st?.note ?? "生成中…"}${
                              st?.phase === "generating" && st.pct ? ` ${st.pct}%` : ""
                            }`}
                      </span>
                      {st?.phase === "generating" && (
                        <span className={styles.angleBar}>
                          <span className={styles.angleBarFill} style={{ width: `${st.pct ?? 0}%` }} />
                        </span>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
            </div>

            <div className={styles.actions}>
              <button
                type="button"
                className={styles.ghostBtn}
                onClick={() => setShowScript((v) => !v)}
              >
                + 自訂生成腳本
              </button>
              {showScript && (
                // TODO(api): submit customScript to a backend clip-generation endpoint once available.
                <textarea
                  className={styles.scriptInput}
                  value={customScript}
                  onChange={(e) => setCustomScript(e.target.value)}
                  placeholder="輸入自訂生成腳本…"
                />
              )}
              {(() => {
                const generating = Object.values(angleStates).some((s) => s.phase === "generating");
                return (
                  <button
                    type="button"
                    className={styles.primaryBtn}
                    disabled={suggesting || generating}
                    onClick={onSuggest}
                  >
                    {suggesting
                      ? "提案切角中…"
                      : generating
                        ? "生成中…"
                        : proposals.length
                          ? "再生成 3 個切角"
                          : "生成更多片段"}
                  </button>
                );
              })()}
              {clipsNote && <div className={styles.hint}>{clipsNote}</div>}
            </div>
          </div>
        )}

        {tab === "ai" && (
          <div className={styles.actions}>
            <div className={styles.head}>AI 模版</div>
            <div className={styles.templates}>
              {templates.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`${styles.tpl} ${templateId === t.id ? styles.tplOn : ""}`}
                  title={t.tagline}
                  onClick={() => setTemplateId(t.id)}
                >
                  {brokenThumbs.has(t.id) ? (
                    <AssetThumb label={t.name} selected={templateId === t.id} />
                  ) : (
                    <span className={styles.tplCard}>
                      <img
                        className={styles.tplImg}
                        src={t.thumb}
                        alt={t.name}
                        loading="lazy"
                        onError={() => setBrokenThumbs((s) => new Set(s).add(t.id))}
                      />
                      <span className={styles.tplName}>{t.name}</span>
                    </span>
                  )}
                </button>
              ))}
            </div>

            <button
              type="button"
              className={styles.primaryBtn}
              disabled={!templateId || restyling}
              onClick={onRestyle}
            >
              {restyling ? "套用中…" : "AI 重新編輯"}
            </button>

            {aiNote && <div className={styles.hint}>{aiNote}</div>}
          </div>
        )}
      </div>
    </div>
  );
}
