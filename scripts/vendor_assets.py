"""把 Clark 與 Anri 的素材複製進 assets/。

assets/ 已進 git，日常改素材直接改檔案、走一般 git 流程即可。
這支腳本只在需要「從上游重新同步」時使用（會整棵覆蓋 assets/，蓋掉本地手改）。
刻意不搬 BGM —— Kevin MacLeod 的曲目是 CC BY 4.0（非 CC0），對外發布需署名，
本版不做 BGM。

用法：
    uv run python scripts/vendor_assets.py
    uv run python scripts/vendor_assets.py --hackathon-root /path/to/Hackathon
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HACKATHON_ROOT = REPO_ROOT.parent


def _copy_tree(src: Path, dst: Path, label: str) -> int:
    if not src.exists():
        sys.exit(f"❌ 找不到 {label}：{src}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return sum(1 for p in dst.rglob("*") if p.is_file())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hackathon-root", type=Path, default=DEFAULT_HACKATHON_ROOT)
    args = ap.parse_args()

    clark = args.hackathon_root / "Clark-hackathon"
    anri = args.hackathon_root / "anri-hackathon"
    assets = REPO_ROOT / "assets"
    assets.mkdir(exist_ok=True)

    # Clark：兩份 catalog + 100 個花字模板目錄
    for name in ("fx_catalog.json", "filter_catalog.json"):
        src = clark / "dcut" / name
        if not src.exists():
            sys.exit(f"❌ 找不到 Clark 的 {name}：{src}")
        shutil.copy2(src, assets / name)
        print(f"✅ {name}")

    n = _copy_tree(clark / "videos" / "fx", assets / "fx", "Clark 的花字模板")
    print(f"✅ fx/ — {n} 個檔案")

    # Anri：只搬字型（不搬貼圖 —— 團隊決定捨棄那 12 個 emoji；不含 BGM）
    anri_index = anri / "assets" / "index.json"
    if not anri_index.exists():
        sys.exit(
            f"❌ 找不到 Anri 的素材索引：{anri_index}\n"
            f"   他的素材需要先下載：cd {anri} && python tools/fetch_assets.py --yes"
        )
    index = json.loads(anri_index.read_text(encoding="utf-8"))

    kept: list[dict] = []
    for kind, subdir in (("font", "fonts"),):
        (assets / subdir).mkdir(exist_ok=True)
        count = 0
        for a in index["assets"]:
            if a["kind"] != kind:
                continue
            src = anri / "assets" / a["file"]
            if not src.exists():
                sys.exit(f"❌ 找不到 Anri 的素材檔：{src}（請先跑他的 tools/fetch_assets.py）")
            shutil.copy2(src, assets / a["file"])
            kept.append(a)
            count += 1
        print(f"✅ {subdir}/ — {count} 個檔案")

    # 保留授權資訊（OpenMoji CC BY-SA 4.0 / jf-openhuninn OFL 1.1）
    (assets / "index.json").write_text(
        json.dumps({"assets": kept}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"✅ index.json — {len(kept)} 筆（含授權來源）")
    print("\n未搬入 BGM：Kevin MacLeod / incompetech.com 為 CC BY 4.0，需署名，本版不做。")


if __name__ == "__main__":
    main()
