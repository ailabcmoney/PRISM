from backend.llm.agents.assets import AI_EFFECTS, asset_ids, asset_menu
from backend.llm.agents.director import (
    REGEN_FIELDS,
    REGEN_SYSTEM,
    REVISE_SYSTEM,
    SYSTEM as DIRECTOR_SYSTEM,
)


def test_director_prompt_has_no_bgm():
    """本版不做 BGM。讓 LLM 為一個不會被用的欄位做決策只是浪費 token。"""
    for prompt in (DIRECTOR_SYSTEM, REVISE_SYSTEM, REGEN_SYSTEM):
        assert "bgm" not in prompt.lower()
    assert "bgm" not in REGEN_FIELDS


def test_director_prompt_still_has_the_core_rules():
    """移除 BGM 時不小心砍掉別的規則就完了 —— 這些是調過很多輪的資產。"""
    for keeper in (
        "segments",
        "highlight_words",
        "overlay_cues",
        "style",
        "clip_type",
        "usable",
        "語句邊界",
    ):
        assert keeper in DIRECTOR_SYSTEM


def test_director_rules_are_renumbered_without_gaps():
    """規則編號要連續，不能留一個洞。移除 BGM 後是 1-7，加了 fancy_cues 後是 1-8。"""
    for n in range(1, 9):
        assert f"{n}. " in DIRECTOR_SYSTEM
    assert "9. " not in DIRECTOR_SYSTEM


def test_asset_menu_has_the_three_effects():
    menu = asset_menu()
    assert "vfx-bloom" in menu
    assert "vfx-shake" in menu
    assert "vfx-flash" in menu
    assert "laugh_tears" in menu  # 24 Twemoji stickers are now on the AI menu
    assert "bgm" not in menu.lower()


def test_asset_ids_is_the_whitelist():
    ids = asset_ids()
    assert {"vfx-bloom", "vfx-shake", "vfx-flash"} <= ids
    assert "laugh_tears" in ids  # stickers are AI-placeable again
    assert len(ids) == 27  # 24 stickers + 3 effects


def test_ai_effects_exist_in_the_catalog():
    """AI 會挑的特效 id 必須真的在 catalog 裡，否則 render 時查不到。"""
    from backend.catalog.vfx import load_vfx

    catalog_ids = {v.id for v in load_vfx()}
    for eid in AI_EFFECTS:
        assert eid in catalog_ids
