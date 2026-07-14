from __future__ import annotations

from backend.signals.models import CandidateWindow


def merge_windows(windows: list[CandidateWindow]) -> list[CandidateWindow]:
    """重疊視窗合併：分數取最高者，每多一路重疊訊號 +1（多訊號共振加成）。

    evidence 物件原樣保留、只是串接進同一個 list —— 這讓合併後仍能還原
    每一路訊號「未經聯集」的原始區間（見 SignalEvidence.window_start/end）。
    """
    if not windows:
        return []
    ordered = sorted(windows, key=lambda w: w.start)
    merged = [ordered[0]]
    for w in ordered[1:]:
        last = merged[-1]
        if w.start <= last.end:
            merged[-1] = CandidateWindow(
                start=last.start,
                end=max(last.end, w.end),
                score=round(max(last.score, w.score) + 1.0, 1),
                evidence=last.evidence + w.evidence,
            )
        else:
            merged.append(w)
    return merged
