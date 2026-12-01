"""Describe research data, compute explicit analyses and retain reproducibility metadata."""
from importlib.metadata import version
from pathlib import Path

from common import cli, sha
from research_data import data_arguments, finite, load_table, pair


def analyze(args):
    import numpy as np
    import pandas as pd
    from scipy import stats
    frame, source_hash = load_table(args.input, args.sheet, args.variable)
    numeric = frame.select_dtypes(include="number").replace([np.inf, -np.inf], np.nan)
    descriptive = {}
    for key, series in numeric.items():
        descriptive[key] = {"n": int(series.count()), "mean": finite(series.mean()),
                            "sample_sd": finite(series.std(ddof=1)), "median": finite(series.median()),
                            "min": finite(series.min()), "max": finite(series.max()),
                            "nonfinite": int(series.isna().sum() - frame[key].isna().sum())}
    result = {"status": "PASS", "source": str(args.input), "input_sha256": source_hash,
              "analysis_code_sha256": sha(Path(__file__).read_bytes()),
              "loader_code_sha256": sha((Path(__file__).parent / "research_data.py").read_bytes()),
              "data_kind": args.data_kind, "software": {name: version(name) for name in ("numpy", "pandas", "scipy")},
              "parameters": {"columns": args.columns, "analysis": args.analysis, "sheet": args.sheet,
                             "variable": args.variable, "date": args.date, "frequency": args.frequency,
                             "assumptions": args.assumptions, "random_seed": None},
              "rows": len(frame), "columns": [{"name": key, "dtype": str(value.dtype),
                                               "missing": int(value.isna().sum())} for key, value in frame.items()],
              "descriptive": descriptive}
    if args.analysis != "describe":
        x, y = pair(frame, args.columns, independent=args.analysis == "welch")
        if min(len(x), len(y)) < 3:
            raise ValueError("每組或完整配對須至少有 3 筆")
        if np.ptp(x) == 0 or np.ptp(y) == 0:
            raise ValueError("變異數為零，指定方法的推論無法安全解讀")
        inference = bool(args.assumptions and args.assumptions.strip())
        if args.analysis in ("welch", "paired-t") and not inference:
            raise ValueError("檢定前需要 --assumptions 記錄抽樣設計與適用條件")
        coefficients = {}
        for kind, function in {"pearson": stats.pearsonr, "spearman": stats.spearmanr}.items():
            fit = function(x, y) if args.analysis == kind else None
            if fit is not None:
                coefficients = {"coefficient": finite(fit.statistic), "p_value": finite(fit.pvalue) if inference else None}
        if args.analysis == "ols":
            fit = stats.linregress(x, y)
            coefficients = {"slope": finite(fit.slope), "intercept": finite(fit.intercept),
                            "r_squared": finite(fit.rvalue ** 2), "p_value": finite(fit.pvalue) if inference else None,
                            "slope_standard_error": finite(fit.stderr) if inference else None}
        if args.analysis in ("welch", "paired-t"):
            if args.analysis == "paired-t" and np.ptp(x - y) == 0:
                raise ValueError("配對差值變異數為零")
            fit = stats.ttest_ind(x, y, equal_var=False) if args.analysis == "welch" else stats.ttest_rel(x, y)
            interval = fit.confidence_interval()
            coefficients = {"t": finite(fit.statistic), "p_value": finite(fit.pvalue), "df": finite(fit.df),
                            "mean_difference_ci95": [finite(interval.low), finite(interval.high)]}
        result["analysis"] = {"method": args.analysis, "n_x": len(x), "n_y": len(y),
                              "removed_x": len(frame) - len(x), "removed_y": len(frame) - len(y),
                              "inferential_status": "assumptions-user-supplied" if inference else "descriptive-only",
                              **coefficients}
    if args.date:
        if args.date not in frame or args.date in numeric:
            raise ValueError("日期欄須為 ISO 日期文字或原生日期型態")
        dates = pd.to_datetime(frame[args.date], format="ISO8601", errors="coerce", utc=True)
        if not dates.notna().any() or numeric.empty:
            raise ValueError("時間序列需有可解析日期及數值欄")
        values = numeric.loc[dates.notna()].set_axis(pd.DatetimeIndex(dates.dropna()), axis=0).sort_index()
        means = values.resample(args.frequency).mean()
        if len(means) > 100000:
            raise ValueError("時間序列區間太長")
        result["time_series"] = {"timezone": "UTC", "aggregation": "mean", "invalid_dates": int(dates.isna().sum()),
                                 "duplicates": int(values.index.duplicated().sum()),
                                 "periods": [{"time": index.isoformat(), "values": {key: finite(value)
                                     for key, value in series.items()}} for index, series in means.iterrows()]}
    return result


def setup(parser):
    data_arguments(parser)
    parser.add_argument("--analysis", choices=("describe", "pearson", "spearman", "ols", "welch", "paired-t"),
                        default="describe")
    parser.add_argument("--columns", nargs=2)
    parser.add_argument("--assumptions", help="研究設計、樣本獨立性或配對，以及方法適用條件的已查核敘述")
    parser.add_argument("--date")
    parser.add_argument("--frequency", choices=("D", "W", "MS", "YS"), default="D")


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, analyze, setup))
