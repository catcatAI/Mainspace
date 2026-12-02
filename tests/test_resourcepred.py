from runtime.resourcepred import (linear_trend, capacity_forecast, hot_items,
                                 is_rising_fast, TrendResult)


def test_linear_trend_rising():
    samples = [(1.0, 10.0), (2.0, 20.0), (3.0, 30.0)]
    t = linear_trend(samples)
    assert t.direction == "rising"
    assert t.slope == 10.0
    assert t.r_squared == 1.0
    assert t.predicted == 40.0  # at t=4


def test_linear_trend_falling():
    samples = [(1.0, 30.0), (2.0, 20.0), (3.0, 10.0)]
    t = linear_trend(samples)
    assert t.direction == "falling"
    assert t.slope == -10.0


def test_linear_trend_stable():
    samples = [(1.0, 5.0), (2.0, 5.0), (3.0, 5.0)]
    t = linear_trend(samples)
    assert t.direction == "stable"
    assert t.slope == 0.0


def test_linear_trend_single():
    t = linear_trend([(1.0, 7.0)])
    assert t.direction == "stable"
    assert t.predicted == 7.0


def test_linear_trend_empty():
    t = linear_trend([])
    assert t.predicted == 0.0


def test_linear_trend_future_t():
    samples = [(1.0, 10.0), (2.0, 20.0)]
    t = linear_trend(samples, future_t=5.0)
    assert t.predicted == 50.0


def test_capacity_forecast():
    samples = [(1.0, 10.0), (2.0, 20.0), (3.0, 30.0)]
    fc = capacity_forecast(samples, horizon=3)
    assert len(fc) == 3
    assert fc[0]["t"] == 4.0
    assert fc[0]["predicted"] == 40.0
    assert fc[2]["t"] == 6.0


def test_capacity_forecast_empty():
    assert capacity_forecast([]) == []


def test_hot_items():
    counts = {"a": 5, "b": 10, "c": 3}
    assert hot_items(counts, top_n=2) == [("b", 10), ("a", 5)]


def test_is_rising_fast():
    t = linear_trend([(1.0, 10.0), (2.0, 100.0)])
    assert is_rising_fast(t) is True
    t2 = linear_trend([(1.0, 10.0), (2.0, 10.05)])
    assert is_rising_fast(t2, threshold=0.1) is False


def test_trend_result_to_dict():
    t = TrendResult(slope=1.0, intercept=2.0, r_squared=0.9, direction="rising", predicted=3.0)
    d = t.to_dict()
    assert d["slope"] == 1.0
    assert d["direction"] == "rising"
