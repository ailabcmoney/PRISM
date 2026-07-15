import collections

from backend.catalog.templates import FAMILY_COLOR_TAG, load_templates

# 前端 web/src/mock/assets.ts 的 TEMPLATE_COLOR_TAGS（去掉「全部」）
FRONTEND_TAGS = {"暖色", "冷色", "螢光", "黑白"}


def test_catalog_offers_all_100_templates():
    assert len(load_templates()) == 100


def test_every_family_has_a_colour_tag():
    families = {t.family for t in load_templates()}
    assert families == set(FAMILY_COLOR_TAG)
    assert len(families) == 10


def test_colour_tags_match_the_frontend_filter_chips():
    """前端的色系篩選只認這四個值，多一個就會篩不到。"""
    assert set(FAMILY_COLOR_TAG.values()) == FRONTEND_TAGS
    for t in load_templates():
        assert t.color_tag in FRONTEND_TAGS


def test_each_family_has_exactly_ten_templates():
    """Clark 的 catalog 紀律：10 家族 × 10 支，同家族內 motion 骨架不重複。"""
    counts = collections.Counter(t.family for t in load_templates())
    assert set(counts.values()) == {10}


def test_frontend_mock_template_ids_are_mostly_fabricated():
    """前端 mock 的 18 支 id 只有 7 支是真的 —— 其餘 11 支是切版時憑印象編的
    （例如 mock 的 jingxia-01-zoom 實際叫 jingxia-01-zoompunch、
    mock 的 retie-02-flame 實際是 retie-04-flame）。

    這不影響契約：catalog 由後端提供，前端接 API 後 mock 的 id 一律作廢。
    這個測試把事實釘住，免得有人又以為那些 id 是真的。
    """
    ids = {t.id for t in load_templates()}

    real_in_mock = {
        "baofxiao-01-slam", "baofxiao-02-bounce", "baochong-01-count",
        "baochong-03-rocket", "ktv-01-wipe", "ktv-06-ktvball", "ganga-02-crow",
    }
    fabricated_in_mock = {
        "jingxia-01-zoom", "jingxia-05-glitch", "jinju-02-fadeout",
        "jinju-06-typewriter", "chaofeng-03-strike", "chaofeng-08-stamp",
        "retie-02-flame", "retie-05-speedline", "biaoti-01-slide",
        "biaoti-04-split", "xuannian-03-countdown",
    }

    assert real_in_mock <= ids
    assert not (fabricated_in_mock & ids)


def test_every_template_has_a_thumbnail():
    for t in load_templates():
        assert t.thumbnail_url.startswith("/api/assets/thumbs/templates/")
        assert t.thumbnail_url.endswith(".gif")
