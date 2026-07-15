from backend.llm.agents.director import SYSTEM

FAMILIES = [
    "baofxiao", "baochong", "biaoti", "chaofeng", "ganga",
    "jingxia", "jinju", "ktv", "retie", "xuannian",
]


def test_system_prompt_documents_fancy_cues():
    assert "fancy_cues" in SYSTEM


def test_system_prompt_lists_all_fancy_families():
    for fam in FAMILIES:
        assert fam in SYSTEM, f"prompt 未列出花字家族 {fam}"
