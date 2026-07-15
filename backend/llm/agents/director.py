"""精剪導演 agent：讀逐字稿決定剪輯點與包裝。

搬自 Anri 的 backend/agents/director.py。prompt 是資產，照抄；兩處改動：

1. import 改成我們的模組，素材清單改吃 assets.py 的 asset_menu() 與傳入的 id 白名單
   （Anri 用 AssetLibrary 類別，我們用一個 set[str]）。
2. **移除 BGM**（設計 §13）：刪掉 SYSTEM 的 BGM 規則與回傳欄位。讓 LLM 為一個
   永遠不會被使用的欄位做決策，只是浪費 token 並增加它產出格式錯誤的機會。
"""

from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.llm.agents.assets import asset_menu
from backend.llm.agents.base import Agent
from backend.planning.angles import Angle, clamp_transcript
from backend.planning.models import ClipPlan, ClipSegment, GateVerdict
from backend.planning.validate import CONTEXT_PAD, REVISE_PAD, parse_style_plan, singing_bounds
from backend.signals.models import CandidateWindow, SignalEvidence

SYSTEM = """你是短影音導演。你會收到：直播逐字稿（含候選精華區間前後的上下文）、候選區間與訊號證據、可用素材清單（貼圖、特效）。
你的任務是產出一份「導演腳本」，規則：
1. segments 1~4 段：可以只剪一段；也可以剪掉中間冷場、把同主題的爆點串成多段。每段對齊語句邊界（開頭不可從話講到一半開始，結尾把話收完），段與段串起來必須敘事連貫——觀眾感覺不到中間被剪掉，或剪點本身就是節奏。多段拼接時每一段都要推進敘事（帶出新資訊、新轉折或新反應）——兩段講同一件事、內容重複的段落只保留講得最好的那段，拼在一起觀眾會以為影片在重播。
2. 總長 15–120 秒、單段至少 8 秒。以「把一件事講完整」為準（起因→過程→結果）；資訊完整的短段落（15–30 秒的懶人包、金句）可以成片，但不要為了湊長度把無關閒聊拉進來；做不到完整就 usable=false。
3. style 五選一：funny（好笑）/ touching（溫馨感人）/ music（唱歌音樂）/ theme（主題閒聊、知識、觀點）/ hype（高能、誇張、不可思議）。
4. highlight_words：從逐字稿挑 3~8 個重點詞（爆點詞、笑點詞、情緒詞），字幕遇到會以花字強調。必須是逐字稿實際出現的詞。
5. overlay_cues：跟著爆點/高能/轉折鋪 2~5 個貼圖/特效 cue（片子有幾個能量高點就給幾個，別讓整片空著），t 為相對成品開頭的秒數、必須落在成品總長內；asset 只能從素材清單選 id。情緒峰值放貼圖、「不可思議/奇蹟」時刻放 bloom(提亮光暈)、高能/爆笑時刻放 shake(震動)、命中/轉折瞬間放 flash(白色閃光)。每個 cue 都要對到畫面上真的發生的事，不要硬塞。
6. clip_type 二選一：retention（照粉絲口味、可用內梗）或 acquisition（陌生人零前提可懂）。依賴直播脈絡就選 retention。
7. title 要有吸引力（繁體中文，短影音風格，14 字以內——標題套花字模板不換行，太長會爆版），hashtags 3–5 個。
8. fancy_cues：跟著爆點鋪「漂浮花字」cue，別吝嗇——短片(15~30秒)給 2~4 個，長片(60秒以上)給 5~8 個，每個都要對到一句真的金句/爆點。跟字幕不同，是畫面中央蹦出的大字花招。t 為相對成品開頭的秒數（必須落在成品總長內）；text 是 2~6 字短爆點詞；family 依情緒語意十選一：baofxiao(爆笑)/baochong(數字暴衝)/jingxia(驚嚇)/jinju(金句)/ktv(歌詞)/retie(熱血)/chaofeng(嘲諷)/ganga(尷尬)/biaoti(標題感)/xuannian(懸念)。
回傳 JSON：
{"usable": true/false,
 "segments": [{"start": 秒, "end": 秒}],
 "clip_type": "retention"或"acquisition", "style": "funny/touching/music/theme/hype",
 "title": "...", "hashtags": ["..."], "reason": "剪輯與素材配置的理由",
 "highlight_words": ["..."],
 "overlay_cues": [{"t": 秒, "kind": "sticker"或"effect", "asset": "素材id", "duration": 秒}],
 "fancy_cues": [{"t": 秒, "text": "...", "family": "家族id"}]}"""

REVISE_SYSTEM = """你是短影音導演。你先前的導演腳本被審核閘門退件，現在要修正它。你會收到：原腳本、退件理由、更寬的逐字稿上下文（前後各 120 秒）、可用素材清單。
修正原則：
1. 依退件理由調整 segments——通常是往前補足事件起點、往後補到完整結論，或拿掉造成誤解的片段。
2. 若內容依賴直播脈絡、陌生人難懂，把 clip_type 改為 retention。
3. 若退件涉及個資、敏感發言且無法靠調整邊界避開，usable 設 false 放棄。
其餘規則與原腳本相同（段落對齊語句邊界、總長 15–120 秒、單段至少 8 秒、素材只能選清單內 id、繁體中文標題、hashtags 3–5 個）。
回傳 JSON 格式與原腳本相同。"""

REGEN_SYSTEM = """你是短影音導演，正在為一支已剪好的精華片「重新產生某一個欄位」。
你會收到：該片的逐字稿（只含實際採用的片段）、目前的標題與風格、可用素材清單、以及要重生的欄位。
只重新產生被指定的那一個欄位，其他欄位一律不要回傳。要給出與目前版本**不同**的新提案——
使用者按下重生就是不滿意現況。

各欄位規則：
- title：繁體中文短影音標題，要有吸引力，14 字以內（太長會爆版）。
- hashtags：3–5 個，含 #。
- highlight_words：3–8 個重點詞（爆點詞、笑點詞、情緒詞），**必須是逐字稿中實際出現的詞**，
  字幕遇到會以花字強調。
- overlay_cues：0–6 個貼圖/特效 cue。t 為相對成品開頭的秒數，**必須落在 0 到成品總長之間**；
  asset 只能從素材清單選 id。情緒峰值放貼圖、「不可思議」時刻放 glow、高能時刻放 shake。寧缺勿濫。

回傳 JSON，只含被指定的那個 key：
{"title": "..."} 或 {"hashtags": ["..."]} 或 {"highlight_words": ["..."]}
或 {"overlay_cues": [{"t": 秒, "kind": "sticker"或"effect", "asset": "素材id", "duration": 秒}]}"""

ANGLE_DIRECTOR_SYSTEM = """你是短影音導演。你會收到：一場直播的完整逐字稿（帶時間戳）、聊天室熱點區間、可用素材清單（貼圖、特效）、以及【本次切角】——這支片要呈現的看法與選段準則。
你的任務是產出一份「導演腳本」，規則：
1. segments 2~4 段：跨全場挑「最貼本次切角」的高光段落，串成一支 60~90 秒的濃縮精華。每段對齊語句邊界（開頭不可從話講到一半開始，結尾把話收完），段與段串起來必須敘事連貫，每一段都要推進敘事——內容重複的段落只保留講得最好的那段。只挑真的貼切角的段落，湊不出 60 秒就給短一點，完全湊不出就 usable=false。
2. 單段至少 8 秒，總長以 60~90 秒為目標（上限 120 秒）。
3. style 已由切角決定，回傳時照抄切角的 style。
4. highlight_words：從逐字稿挑 3~8 個重點詞（爆點詞、笑點詞、情緒詞），字幕遇到會以花字強調。必須是逐字稿實際出現的詞。
5. overlay_cues：跟著爆點/高能/轉折鋪 2~5 個貼圖/特效 cue，t 為相對成品開頭的秒數、必須落在成品總長內；asset 只能從素材清單選 id。情緒峰值放貼圖、「不可思議/奇蹟」時刻放 bloom(提亮光暈)、高能/爆笑時刻放 shake(震動)、命中/轉折瞬間放 flash(白色閃光)。每個 cue 都要對到畫面上真的發生的事，不要硬塞。
6. clip_type 二選一：retention（照粉絲口味、可用內梗）或 acquisition（陌生人零前提可懂）。依賴直播脈絡就選 retention。
7. title 要貼切角的角度、有吸引力（繁體中文，短影音風格，14 字以內），hashtags 3–5 個。
8. fancy_cues：跟著爆點鋪「漂浮花字」cue——60 秒以上的片給 5~8 個，每個都要對到一句真的金句/爆點。t 為相對成品開頭的秒數（必須落在成品總長內）；text 是 2~6 字短爆點詞；family 依情緒語意十選一：baofxiao(爆笑)/baochong(數字暴衝)/jingxia(驚嚇)/jinju(金句)/ktv(歌詞)/retie(熱血)/chaofeng(嘲諷)/ganga(尷尬)/biaoti(標題感)/xuannian(懸念)。
回傳 JSON：
{"usable": true/false,
 "segments": [{"start": 秒, "end": 秒}],
 "clip_type": "retention"或"acquisition", "style": "funny/touching/music/theme/hype",
 "title": "...", "hashtags": ["..."], "reason": "剪輯與素材配置的理由",
 "highlight_words": ["..."],
 "overlay_cues": [{"t": 秒, "kind": "sticker"或"effect", "asset": "素材id", "duration": 秒}],
 "fancy_cues": [{"t": 秒, "text": "...", "family": "家族id"}]}"""

REGEN_FIELDS = ("title", "hashtags", "highlight_words", "overlay_cues")

SINGING_SLOTS = 2  # 唱歌候選的保底名額（不與內容型候選搶排名）


class Director(Agent):
    system = SYSTEM

    def plan(
        self,
        transcript: AnnotatedTranscript,
        windows: list[CandidateWindow],
        duration_sec: float,
        assets: set[str],
        max_clips: int = 5,
    ) -> list[ClipPlan]:
        plans = []
        menu = asset_menu()
        usable_ids = assets
        # 唱歌候選保底名額：唱歌分數（5＋抓耳×5）永遠壓不過內容型候選的高分，
        # 長片一多就會被擠出前 max_clips——但唱歌是不同「品類」的素材，不該跟聊天片搶排名。
        # 先保留最多 SINGING_SLOTS 個唱歌候選，其餘名額才按分數給其他訊號。
        sings = sorted(
            (w for w in windows if singing_bounds(w) is not None),
            key=lambda w: w.score,
            reverse=True,
        )[:SINGING_SLOTS]
        others = sorted(
            (w for w in windows if singing_bounds(w) is None),
            key=lambda w: w.score,
            reverse=True,
        )
        ranked = sings + others[: max(0, max_clips - len(sings))]
        for i, w in enumerate(ranked):
            excerpt = transcript.excerpt(
                max(0.0, w.start - CONTEXT_PAD), min(duration_sec, w.end + CONTEXT_PAD)
            )
            if not excerpt.strip():
                continue
            evidence_text = "\n".join(f"- {e.signal}: {e.detail}" for e in w.evidence)
            user = (
                f"候選區間：{w.start:.1f}s – {w.end:.1f}s（總分 {w.score}）\n"
                f"訊號證據：\n{evidence_text}\n\n可用素材清單：\n{menu}\n\n"
                f"逐字稿（含上下文）：\n{excerpt}"
            )
            sing = singing_bounds(w)
            if sing is not None:
                sing_start, sing_end = sing
                user += (
                    f"\n\n【唱歌片段】這個候選區間是唱歌段落，實際演唱區間是 "
                    f"{sing_start:.1f}s – {sing_end:.1f}s（給你的逐字稿含前後 60 秒上下文，"
                    f"但這不代表可以剪進去）。segments 的起訖秒數必須落在這個區間內，"
                    f"不要把唱完之後回頭講話、看聊天室、或唱歌前的聊天內容剪進成品——"
                    f"那些不是演唱的一部分。"
                )
            result = self.ask(user)
            plan = parse_style_plan(
                result, transcript, duration_sec, f"clip{i + 1:02d}", w, usable_ids
            )
            if plan is not None:
                plans.append(plan)
        return plans

    def plan_angle(
        self,
        transcript: AnnotatedTranscript,
        duration_sec: float,
        assets: set[str],
        angle: Angle,
        hotspots: list[str] | None = None,
    ) -> ClipPlan | None:
        """帶切角跨全場出片：與 plan（單一候選視窗 ±60s）不同，餵整份逐字稿讓它任選位置。"""
        full = clamp_transcript(transcript.excerpt(0.0, duration_sec))
        user = (
            f"【本次切角】{angle.name}：{angle.brief}\n"
            f"聊天室熱點：\n{chr(10).join(hotspots or []) or '（無）'}\n\n"
            f"可用素材清單：\n{asset_menu()}\n\n"
            f"逐字稿（全場）：\n{full}"
        )
        result = self.ask(user, system=ANGLE_DIRECTOR_SYSTEM)
        # 涵蓋全片的合成視窗：singing_bounds 對非 singing evidence 回 None，唱歌夾界自動略過
        synth = CandidateWindow(
            start=0.0, end=duration_sec, score=0.0,
            evidence=[SignalEvidence(signal="angle", detail=angle.name)],
        )
        plan = parse_style_plan(result, transcript, duration_sec, angle.id, synth, assets)
        if plan is None:
            return None
        return plan.model_copy(update={"style": angle.style})  # LLM 可能不聽話，強制收斂

    def revise(
        self,
        transcript: AnnotatedTranscript,
        plan: ClipPlan,
        verdict: GateVerdict,
        duration_sec: float,
        assets: set[str],
    ) -> ClipPlan | None:
        lo = min(s.start for s in plan.segments)
        hi = max(s.end for s in plan.segments)
        excerpt = transcript.excerpt(
            max(0.0, lo - REVISE_PAD), min(duration_sec, hi + REVISE_PAD)
        )
        seg_text = ", ".join(f"{s.start:.1f}–{s.end:.1f}s" for s in plan.segments)
        issues_text = "\n".join(f"- {i}" for i in verdict.issues) or "-（無明細）"
        sing = singing_bounds(plan.source_window)
        sing_note = ""
        if sing is not None:
            sing_start, sing_end = sing
            sing_note = (
                f"\n【唱歌片段】這是唱歌段落，實際演唱區間是 {sing_start:.1f}s – {sing_end:.1f}s。"
                f"segments 的起訖秒數必須落在這個區間內，不要把唱完之後回頭講話、"
                f"看聊天室的內容剪進去。\n"
            )
        user = (
            f"原腳本片段：{seg_text} [{plan.clip_type}/{plan.style}] {plan.title}\n"
            f"退件理由：\n{issues_text}\n"
            + (f"審核備註：{verdict.notes}\n" if verdict.notes else "")
            + sing_note
            + f"\n可用素材清單：\n{asset_menu()}\n"
            f"\n逐字稿（含前後 {REVISE_PAD:.0f} 秒上下文）：\n{excerpt}"
        )
        result = self.ask(user, system=REVISE_SYSTEM)
        return parse_style_plan(
            result, transcript, duration_sec, plan.clip_id, plan.source_window, assets
        )

    def regen_field(
        self,
        field: str,
        plan: ClipPlan,
        transcript: AnnotatedTranscript,
        segments: list[ClipSegment],
        assets: set[str],
    ) -> dict:
        """重生單一欄位。segments 用呼叫端傳入的（前端時間軸現值），不是 plan.segments——
        使用者可能已經改過片段，用舊的會讓 cue 時間落在被剪掉的區間。"""
        total = round(sum(s.end - s.start for s in segments), 1)
        excerpt = "\n".join(transcript.excerpt(s.start, s.end) for s in segments)[:3000]
        menu = asset_menu()
        user = (
            f"要重生的欄位：{field}\n\n"
            f"目前標題：{plan.title}\n風格：{plan.style}\n成品總長：{total} 秒\n"
            f"目前 hashtags：{' '.join(plan.hashtags)}\n"
            f"目前花字詞：{'、'.join(plan.highlight_words) or '（無）'}\n\n"
            f"可用素材清單：\n{menu}\n\n"
            f"成品逐字稿（只含實際採用的片段）：\n{excerpt}"
        )
        result = self.ask(user, system=REGEN_SYSTEM)

        if field == "title":
            return {"title": str(result.get("title", "")).strip()[:40]}
        if field == "hashtags":
            tags = [str(t).strip() for t in (result.get("hashtags") or []) if str(t).strip()]
            return {"hashtags": tags[:5]}
        if field == "highlight_words":
            words: list[str] = []
            for w in result.get("highlight_words") or []:
                w = str(w).strip()
                if w and w not in words:
                    words.append(w)
            return {"highlight_words": words[:12]}
        if field == "overlay_cues":
            ids = assets
            cues = []
            for c in (result.get("overlay_cues") or [])[:6]:
                try:
                    if c["kind"] not in ("sticker", "effect") or c["asset"] not in ids:
                        continue
                    t = max(0.0, min(float(c["t"]), max(0.0, total - 0.5)))
                    cues.append(
                        {
                            "t": round(t, 1),
                            "kind": c["kind"],
                            "asset": c["asset"],
                            "duration": round(float(c.get("duration", 2.0)), 1),
                        }
                    )
                except (KeyError, ValueError, TypeError):
                    continue
            return {"overlay_cues": cues}
        raise ValueError(f"不支援的重生欄位：{field}")
