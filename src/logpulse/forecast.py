"""ML metric forecaster for the Prediction Agent: when will a metric reach its alarm level?

A gradient-boosted model (scikit-learn HistGradientBoostingRegressor, quantile loss 0.5 and 0.9) learns each
service x metric's next window value from its recent history: the last 6 values, their mean, spread and slope, and
the log volume. It is label-free (it learns from the metric itself) and rolled forward up to `horizon_windows` to find
the first window where the median (q0.5) or the upper band (q0.9) reaches the alarm level: that is the predicted
incident and its time range.

Honesty gates (CLAUDE.md §8 rules 3-5):
- trained only on windows up to the prediction's moment (`as_of`): no future data;
- at least `min_train_windows` of history, else it abstains ("not enough history before this moment");
- a backtest per service x metric (fit on the first half of the timeline, forecast each window of the second half one
  step ahead) must beat "the value stays where it is" by `min_improvement_pct`, else it is reported but not used.
The 7-part risk score does not use it: the forecast is shown next to the linear trend with its own track record.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULTS = {"enabled": True, "lags": 6, "horizon_windows": 12, "min_train_windows": 36, "min_test_windows": 20,
            "min_improvement_pct": 5.0, "max_iter": 80}


def _cfg(settings: dict) -> dict:
    return {**DEFAULTS, **(settings.get("forecast") or {})}


def _model(q: float, cfg: dict):
    from sklearn.ensemble import HistGradientBoostingRegressor

    return HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=int(cfg["max_iter"]),
                                         learning_rate=0.1, max_leaf_nodes=15, min_samples_leaf=5,
                                         early_stopping=False, random_state=0)


def _feats(vals: np.ndarray, nlogs: float, lags: int) -> np.ndarray:
    last = vals[-lags:]
    x = np.arange(lags, dtype=float)
    slope = float(np.polyfit(x, last, 1)[0]) if np.ptp(last) > 0 else 0.0
    return np.concatenate([last[::-1], [last.mean(), last.std(), slope, np.log1p(max(nlogs, 0.0))]])


def _rows(vals: np.ndarray, nlogs: np.ndarray, lags: int, idx: range) -> tuple[np.ndarray, np.ndarray]:
    X = np.array([_feats(vals[i - lags:i], nlogs[i - 1], lags) for i in idx])
    return X, vals[list(idx)]


class Forecaster:
    """One per run: series and backtests are cached; forecasts are computed per prediction moment."""

    def __init__(self, windows: pd.DataFrame, window_s: float, settings: dict):
        self.cfg = _cfg(settings)
        self.w = windows
        self.window_s = float(window_s or 600)
        self._series: dict = {}
        self._backtests: dict = {}

    def series(self, svc: str, metric: str) -> pd.DataFrame:
        key = (svc, metric)
        if key not in self._series:
            part = self.w[(self.w["service"] == svc) & self.w[metric].notna() & (self.w["n_logs"] >= 5)]
            self._series[key] = part.sort_values("window_start")[["window_start", metric, "n_logs"]].reset_index(drop=True)
        return self._series[key]

    def backtest(self, svc: str, metric: str) -> dict:
        """The service's windows in time order: the first half trains, every window of the second half is forecast one
        step ahead; MAE vs 'last value'. Split by the series' own windows, not the clock, so logs with long gaps
        (OpenStack: most of one service's windows fall in one part of the timeline) still get a fair half/half."""
        key = (svc, metric)
        if key in self._backtests:
            return self._backtests[key]
        lags, s = int(self.cfg["lags"]), self.series(svc, metric)
        vals, nlogs = s[metric].to_numpy(float), s["n_logs"].to_numpy(float)
        cut = len(s) // 2
        train = list(range(lags, cut))
        test = list(range(max(cut, lags), len(s)))
        out: dict = {"n_train": len(train), "n_test": len(test)}
        if len(train) < int(self.cfg["min_train_windows"]) or len(test) < int(self.cfg["min_test_windows"]):
            out.update(passed=False, reason="too few windows to check it on the second half")
        elif np.ptp(vals[train]) == 0:
            out.update(passed=False, reason="the metric is flat in the first half")
        else:
            Xtr, ytr = _rows(vals, nlogs, lags, train)
            Xte, yte = _rows(vals, nlogs, lags, test)
            pred = _model(0.5, self.cfg).fit(Xtr, ytr).predict(Xte)
            mae_m = float(np.mean(np.abs(pred - yte)))
            mae_n = float(np.mean(np.abs(vals[[i - 1 for i in test]] - yte)))
            imp = 100.0 * (1 - mae_m / mae_n) if mae_n > 0 else 0.0
            out.update(mae_model=round(mae_m, 4), mae_last_value=round(mae_n, 4), improvement_pct=round(imp, 1),
                       passed=imp >= float(self.cfg["min_improvement_pct"]))
            if not out["passed"]:
                out["reason"] = "no better than assuming the value stays where it is"
        self._backtests[key] = out
        return out

    def forecast(self, svc: str, metric: str, as_of, alarm: float) -> dict:
        cfg, lags = self.cfg, int(self.cfg["lags"])
        s = self.series(svc, metric)
        s = s[s["window_start"] <= pd.Timestamp(as_of)]
        horizon = int(cfg["horizon_windows"])
        base = {"metric": metric, "model": "gradient boosting (quantile 0.5 / 0.9)", "alarm": round(float(alarm), 4),
                "horizon_minutes": round(horizon * self.window_s / 60), "trained_windows": max(0, len(s) - lags)}
        if len(s) - lags < int(cfg["min_train_windows"]):
            return {**base, "status": "abstain", "used": False,
                    "reason": f"only {len(s)} windows of history before this moment"}
        vals, nlogs = s[metric].to_numpy(float), s["n_logs"].to_numpy(float)
        if np.ptp(vals) == 0:
            return {**base, "status": "abstain", "used": False, "reason": "the metric has been flat"}
        X, y = _rows(vals, nlogs, lags, range(lags, len(s)))
        m50, m90 = _model(0.5, cfg).fit(X, y), _model(0.9, cfg).fit(X, y)
        hist, nl, path = list(vals[-lags:]), float(nlogs[-1]), []
        for h in range(1, horizon + 1):
            x = _feats(np.array(hist[-lags:]), nl, lags).reshape(1, -1)
            p50, p90 = float(m50.predict(x)[0]), float(m90.predict(x)[0])
            path.append([round(h * self.window_s / 60), round(p50, 4), round(max(p50, p90), 4)])
            hist.append(p50)
        bt = self.backtest(svc, metric)
        cur = float(vals[-1])
        first = lambda col: next((p[0] for p in path if p[col] >= alarm), None)  # noqa: E731
        out = {**base, "status": "ok", "current": round(cur, 4), "path": path, "backtest": bt,
               "used": bool(bt.get("passed")), "already_beyond": cur >= alarm,
               "eta_minutes_low": first(2), "eta_minutes_high": first(1)}
        out["crosses"] = out["already_beyond"] or out["eta_minutes_low"] is not None
        if not out["used"]:
            out["reason"] = f"reported only: {bt.get('reason', 'failed its backtest')}"
        return out

    def for_service(self, svc: str, as_of, alarms: dict) -> list[dict]:
        if not self.cfg.get("enabled", True):
            return []
        return [self.forecast(svc, m, as_of, alarms[(s, m)]["alarm"]) for (s, m) in alarms if s == svc]


def sentence(fcs: list[dict]) -> str:
    """One plain sentence for the prediction text (only forecasts that passed their backtest are stated as results)."""
    used = [f for f in fcs if f.get("used")]
    if not used:
        why = next((f.get("reason") for f in fcs if f.get("status") == "abstain"), None)
        return f" ML forecast not used here: {why}." if why else ""
    hits = [f for f in used if f.get("crosses")]
    if not hits:
        h = used[0]["horizon_minutes"]
        return (f" ML forecast (gradient boosting, held-out error {used[0]['backtest']['improvement_pct']:g} % below "
                f"'last value'): no metric reaches its alarm level in the next {h} min.")
    f = min(hits, key=lambda x: 0 if x.get("already_beyond") else (x.get("eta_minutes_low") or 1e9))
    when = ("is already at or above its alarm level" if f.get("already_beyond") else
            f"reaches its alarm level in about {f['eta_minutes_low']}"
            + (f"–{f['eta_minutes_high']}" if f.get("eta_minutes_high") and f['eta_minutes_high'] != f['eta_minutes_low']
               else "") + " min")
    return (f" ML forecast (gradient boosting, held-out error {f['backtest']['improvement_pct']:g} % below "
            f"'last value'): {f['metric']} {when}.")
