"""Copywriter：組三行貼文文案；截長、hashtag 補 #、缺 hook 或 LLM 掛回 None。"""
from backend.llm.agents.copywriter import Copywriter
from backend.llm.client import FakeLLM


class _Boom:
    def complete_json(self, system, user):
        raise RuntimeError("gateway down")


def test_composes_three_line_copy():
    llm = FakeLLM([{"hook": "這抖內也太狂", "body": "全場驚呆的瞬間，追蹤不錯過",
                    "hashtags": ["直播精華", "#抖內"]}])
    out = Copywriter(llm).write("標題", ["#t"], "原因", "逐字稿…", ["666", ""], ["youtube"])
    assert out == "這抖內也太狂\n全場驚呆的瞬間，追蹤不錯過\n#直播精華 #抖內"
    system, user = llm.calls[0]
    assert "YouTube Shorts" in user   # 平台語氣提示進了 prompt
    assert "666" in user              # 觸發訊息進了 prompt（空字串被濾掉）
    assert "原因" in user and "標題" in user


def test_truncates_and_caps():
    llm = FakeLLM([{"hook": "Ａ" * 40, "body": "Ｂ" * 80,
                    "hashtags": [f"t{i}" for i in range(8)]}])
    out = Copywriter(llm).write("t", [], "", "", [], [])
    hook, body, tags = out.split("\n")
    assert len(hook) == 30 and len(body) == 60
    assert tags.split() == ["#t0", "#t1", "#t2", "#t3", "#t4"]  # 至多 5 個、逐一補 #


def test_missing_hook_returns_none():
    assert Copywriter(FakeLLM([{"body": "x", "hashtags": []}])).write("t", [], "", "", [], []) is None


def test_llm_error_returns_none():
    assert Copywriter(_Boom()).write("t", [], "", "", [], []) is None


def test_no_platform_defaults_generic():
    llm = FakeLLM([{"hook": "鉤子", "body": "", "hashtags": []}])
    assert Copywriter(llm).write("t", [], "", "", [], ["unknown-platform"]) == "鉤子"
    assert "通用短影音平台" in llm.calls[0][1]  # 未知平台被忽略 → 走通用語氣
