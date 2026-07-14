"""審片閘門 agent：攔截會出事的片（風險、嚴重斷裂、拉新片可理解性）。

搬自 Anri 的 backend/agents/reviewer.py。定位「攔出包不追求完美」是資產，照抄；
只改 import 來源。
"""

from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.llm.agents.base import Agent
from backend.planning.models import ClipPlan, GateVerdict


class Reviewer(Agent):
    system = """你是短影音發佈前的最後一道審核閘門，你的職責是「攔截會出事的片」，不是追求剪輯完美。
兩個背景認知，判斷前先記住：
- 逐字稿由語音辨識自動產生，必然含辨識錯字與破碎口語（人名、遊戲術語、感謝禮物的口頭禪常被錯認）。文字讀起來不通順 ≠ 影片有問題——實際影片有畫面、語氣、字幕輔助。
- 短影音從對話中段切入（in medias res）是業界常態，「開頭承接前文」「收尾不夠有力」都是普通短影音的正常樣貌，不是缺陷。
只有以下三類才退件：
1. 出包風險（從嚴，最重要）：個資露出（本名/住址/電話/帳號）、敏感或爭議發言、脫離上下文會嚴重誤解並傷害主播形象的內容。
2. 嚴重斷裂（從寬）：開頭或結尾切在一句話的正中間，或整段完全無法理解在講什麼——「不夠完整」不算，「根本不成立」才算。
3. 可理解性（僅對 acquisition 檢查）：陌生人完全看不懂才退；retention 片是給熟粉看的，依賴脈絡與內梗是預期行為，不檢查此項。
- 片段可能由多段拼接而成（逐字稿中以「（剪接點）」標示）。跨段跳躍是剪輯手法，不是斷裂缺陷；只有單段內部切在半句話才算嚴重斷裂。
平庸不是退件理由（平庸交給數據淘汰）。如果只是「可以更好」，請通過（passed=true）並把改進建議寫在 notes。
回傳 JSON：{"passed": true/false, "issues": ["問題1", ...], "notes": "整體評語"}"""

    MUSIC_SYSTEM = """你是短影音發佈前的最後一道審核閘門，你的職責是「攔截會出事的片」，不是追求剪輯完美。
這支片是【唱歌段落】，審核標準跟一般聊天片不同，先記住這件事：
- 逐字稿由語音辨識自動產生。ASR 對唱歌的辨識極差是正常且預期的現象——歌詞會被拉長母音打散、
  同音錯字、破碎短句，觀眾看片時聽的是主播的歌聲與畫面，不是逐字稿文字。
  **絕對不可以**用「逐字稿無法判讀語意」「可理解性不足」「陌生觀眾看不懂在講什麼」這類理由退件，
  這對唱歌片不適用，唱歌片本來就不是靠文字內容溝通的。
只有以下兩類才退件：
1. 出包風險（從嚴，最重要）：個資露出（本名/住址/電話/帳號）、敏感或爭議發言、脫離上下文會嚴重誤解並傷害主播形象的內容。
2. 演唱段落不完整或夾雜非演唱內容（從寬但要抓真問題）：
   - 開頭或結尾切在一句歌詞/一個樂句的正中間，明顯還沒唱完就切了。
   - 片段裡混進了「唱完之後回頭講話」「看聊天室、回覆留言」等非演唱內容——這是嚴重瑕疵，因為
     觀眾會覺得影片主題不一致（本來在看唱歌，突然變成聊天畫面）。
   - 完全聽不出是在唱一段完整的歌（不成調、只有零星幾個字）。
不是問題、不能作為退件理由：逐字稿本身破碎難讀、歌詞辨識錯字、看不懂「歌詞在講什麼故事」。
平庸不是退件理由（平庸交給數據淘汰）。如果只是「可以更好」，請通過（passed=true）並把改進建議寫在 notes。
回傳 JSON：{"passed": true/false, "issues": ["問題1", ...], "notes": "整體評語"}"""

    @staticmethod
    def _is_singing(plan: ClipPlan) -> bool:
        return plan.style == "music" or any(
            e.signal == "singing" for e in plan.source_window.evidence
        )

    def review(self, plan: ClipPlan, transcript: AnnotatedTranscript) -> GateVerdict:
        excerpt = "\n---（剪接點）---\n".join(
            transcript.excerpt(s.start, s.end) for s in plan.segments
        )
        seg_text = ", ".join(f"{s.start:.1f}–{s.end:.1f}s" for s in plan.segments)
        user = (
            f"clip_type: {plan.clip_type}\n標題: {plan.title}\n"
            f"片段: {seg_text}（總長 {plan.total_len:.1f}s）\n\n剪輯區間逐字稿：\n{excerpt}"
        )
        system = self.MUSIC_SYSTEM if self._is_singing(plan) else None
        result = self.ask(user, system=system)
        return GateVerdict(
            passed=bool(result.get("passed")),
            issues=[str(i) for i in result.get("issues", [])],
            notes=str(result.get("notes", "")),
        )
