"""Phase 5.5 資源預測（軟體層）：容量趨勢、熱資料預測（建議，非決策）。

純軟體、無硬體依賴。AI 建議不直接修改系統狀態。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class TrendResult:
    slope: float
    intercept: float
    r_squared: float
    direction: str  # "rising" | "falling" | "stable"
    predicted: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "slope": self.slope, "intercept": self.intercept,
            "r_squared": self.r_squared, "direction": self.direction,
            "predicted": self.predicted,
        }


def _mean(xs: list[float]) -> float:
    if not xs:
        return 0.0
    return sum(xs) / len(xs)


def linear_trend(samples: list[tuple[float, float]], future_t: float | None = None) -> TrendResult:
    """最小二乘線性趨勢擬合。

    samples: [(t, value), ...]。future_t: 預測時間點（預設最後樣本時間 + 1 單位）。
    """
    if len(samples) < 2:
        # not enough data
        last_v = samples[-1][1] if samples else 0.0
        return TrendResult(slope=0.0, intercept=last_v, r_squared=0.0,
                           direction="stable", predicted=last_v)
    xs = [s[0] for s in samples]
    ys = [s[1] for s in samples]
    n = len(xs)
    mx = _mean(xs)
    my = _mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    slope = num / den if den != 0 else 0.0
    intercept = my - slope * mx
    # r_squared
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - my) ** 2 for y in ys)
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0
    if future_t is None:
        future_t = xs[-1] + 1.0
    predicted = slope * future_t + intercept
    if slope > 1e-9:
        direction = "rising"
    elif slope < -1e-9:
        direction = "falling"
    else:
        direction = "stable"
    return TrendResult(slope=round(slope, 6), intercept=round(intercept, 6),
                       r_squared=round(r2, 6), direction=direction,
                       predicted=round(predicted, 6))


def capacity_forecast(samples: list[tuple[float, float]], horizon: int = 5) -> list[dict[str, Any]]:
    """預測未來 horizon 個時間點的容量值。"""
    if not samples:
        return []
    trend = linear_trend(samples)
    last_t = samples[-1][0]
    step = 1.0
    if len(samples) >= 2:
        step = samples[-1][0] - samples[-2][0]
        if step == 0:
            step = 1.0
    out = []
    for i in range(1, horizon + 1):
        t = last_t + step * i
        out.append({"t": round(t, 6), "predicted": round(trend.slope * t + trend.intercept, 6)})
    return out


def hot_items(access_counts: dict[str, int], top_n: int = 5) -> list[tuple[str, int]]:
    """熱資料預測：依存取次數排序，回傳 top_n。"""
    items = sorted(access_counts.items(), key=lambda kv: kv[1], reverse=True)
    return items[:top_n]


def is_rising_fast(trend: TrendResult, threshold: float = 0.1) -> bool:
    """容量是否快速上升（建議關注，非決策）。"""
    return trend.slope > threshold


__all__ = ["TrendResult", "linear_trend", "capacity_forecast", "hot_items",
           "is_rising_fast"]
