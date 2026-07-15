import pytest
from pydantic import ValidationError

from backend.domain.clip import (
    Clip,
    FilterItem,
    StickerItem,
    TextItem,
    TextSpan,
    TextStyle,
    Track,
    VfxItem,
    VideoSegment,
)

# 逐字抄自 web/src/types/index.ts。前端型別是契約基準 —— 後端欄位一旦漂移就接不上，
# 這份對照表就是守衛。前端型別若有變動，這裡要同步更新（且必須是雙方談定的）。
FRONTEND_FIELDS: dict[type, set[str]] = {
    Clip: {"id", "sessionId", "title", "coverAt", "tags", "reason", "segments", "tracks"},
    VideoSegment: {
        "id", "srcStart", "srcEnd", "transitionOut",
        "score", "signalLabel", "trigUser", "trigText",
    },
    Track: {"id", "kind", "hidden", "locked", "items"},
    TextItem: {"id", "start", "end", "kind", "text", "x", "y", "style", "spans"},
    TextStyle: {
        "templateId", "fontFamily", "fontSize", "color", "strokeWidth",
        "strokeColor", "shadow", "align", "scale",
        "bold", "italic", "strikethrough", "background",
    },
    TextSpan: {"start", "length", "style"},
    StickerItem: {"id", "start", "end", "kind", "assetId", "x", "y", "scale"},
    VfxItem: {"id", "start", "end", "kind", "effectId", "intensity"},
    FilterItem: {"id", "start", "end", "kind", "filterId"},
}


@pytest.mark.parametrize("model", list(FRONTEND_FIELDS), ids=lambda m: m.__name__)
def test_model_fields_match_the_frontend_types_exactly(model):
    """後端的欄位集合必須跟 web/src/types/index.ts 完全一致 —— 不多也不少。

    多一個欄位：前端 extra="forbid" 之外的東西，contract 說不通。
    少一個欄位：前端送過來會被 extra="forbid" 擋掉。
    """
    actual = {f.alias or name for name, f in model.model_fields.items()}
    assert actual == FRONTEND_FIELDS[model]

CLIP_JSON = {
    "id": "clip1",
    "sessionId": "sess1",
    "title": "抖內暴衝的那三分鐘",
    "coverAt": 2.0,
    "segments": [
        {
            "id": "seg1", "srcStart": 100.0, "srcEnd": 115.0,
            "transitionOut": "淡入淡出", "score": 8.2,
            "signalLabel": "暴衝", "trigUser": "阿明", "trigText": "666",
        },
        {
            "id": "seg2", "srcStart": 300.0, "srcEnd": 310.0,
            "transitionOut": None, "score": 6.1,
            "signalLabel": "爆笑", "trigUser": "小華", "trigText": "笑死",
        },
    ],
    "tracks": [
        {
            "id": "t-text", "kind": "text", "hidden": False, "locked": False,
            "items": [{
                "id": "tx1", "kind": "text", "start": 1.0, "end": 4.0,
                "text": "抖內暴衝現場直擊", "x": 50.0, "y": 12.0,
                "style": {
                    "templateId": None, "fontFamily": "jf-openhuninn",
                    "fontSize": 64, "color": "#ffffff", "strokeWidth": 4,
                    "strokeColor": "#000000", "shadow": True,
                    "align": "center", "scale": 100.0,
                    "bold": False, "italic": False, "strikethrough": False,
                    "background": None,
                },
                "spans": [{"start": 2, "length": 2, "style": {"color": "#a855f7"}}],
            }],
        },
        {
            "id": "t-filter", "kind": "filter", "hidden": False, "locked": False,
            "items": [{"id": "f1", "kind": "filter", "start": 0.0,
                       "end": 25.0, "filterId": "color-01-vivid"}],
        },
    ],
}


def test_clip_parses_frontend_json():
    clip = Clip.model_validate(CLIP_JSON)
    assert clip.title == "抖內暴衝的那三分鐘"
    assert len(clip.segments) == 2
    assert clip.tracks[0].items[0].text == "抖內暴衝現場直擊"
    assert clip.tracks[0].items[0].spans[0].style.color == "#a855f7"
    assert clip.tracks[1].items[0].filter_id == "color-01-vivid"


def test_clip_program_duration_is_the_invariant():
    clip = Clip.model_validate(CLIP_JSON)
    assert clip.program_duration() == pytest.approx(25.0)  # 15 + 10


def test_clip_serialises_back_to_camel_case():
    """後端吐回去的 JSON 必須跟前端型別完全一致，否則前端接不上。"""
    clip = Clip.model_validate(CLIP_JSON)
    out = clip.model_dump(by_alias=True)
    assert out["sessionId"] == "sess1"
    assert out["segments"][0]["srcStart"] == 100.0
    assert out["segments"][0]["transitionOut"] == "淡入淡出"
    assert out["tracks"][0]["items"][0]["style"]["templateId"] is None
    assert out["tracks"][1]["items"][0]["filterId"] == "color-01-vivid"


def test_track_item_discriminated_by_kind():
    """kind 決定 item 的形狀。filter item 少了 filterId 必須被拒絕。"""
    bad = {
        **CLIP_JSON,
        "tracks": [{
            "id": "t", "kind": "filter", "hidden": False, "locked": False,
            "items": [{"id": "x", "kind": "filter", "start": 0.0, "end": 1.0}],
        }],
    }
    with pytest.raises(ValidationError):
        Clip.model_validate(bad)


def test_segment_with_inverted_range_is_rejected():
    bad = {**CLIP_JSON, "segments": [
        {"id": "s", "srcStart": 10.0, "srcEnd": 5.0, "transitionOut": None,
         "score": 1.0, "signalLabel": "x", "trigUser": "y", "trigText": "z"},
    ]}
    with pytest.raises(ValidationError, match="srcEnd"):
        Clip.model_validate(bad)


def test_item_with_inverted_range_is_rejected():
    bad = {**CLIP_JSON, "tracks": [{
        "id": "t", "kind": "filter", "hidden": False, "locked": False,
        "items": [{"id": "f", "kind": "filter", "start": 9.0, "end": 3.0,
                   "filterId": "color-01-vivid"}],
    }]}
    with pytest.raises(ValidationError, match="end"):
        Clip.model_validate(bad)
