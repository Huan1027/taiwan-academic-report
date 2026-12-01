"""Export a source-labelled, reproducible, font-checked research figure."""
import io
from importlib.metadata import version
from pathlib import Path

from common import cli, save, sha, target
from research_data import data_arguments, load_table, pair


def execute(args):
    if not 150 <= args.dpi <= 1200:
        raise ValueError("解析度需介於 150–1200 dpi")
    if any(not value.strip() or len(value) > 250 for value in (args.title, args.x_unit, args.y_unit, args.source)):
        raise ValueError("標題、單位與來源需明確提供且各最多 250 字")
    output = target(args.out, args.workspace)
    fmt = output.suffix.lower().removeprefix(".")
    if fmt not in {"png", "svg", "pdf"}:
        raise ValueError("圖表格式須為 PNG、SVG 或 PDF")
    if output.exists():
        raise FileExistsError(output)
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import font_manager, ft2font, pyplot as plt
    frame, digest = load_table(args.input, args.sheet, args.variable)
    x, y = pair(frame, args.columns)
    if len(x) < 2:
        raise ValueError("圖表需有至少兩筆有效配對")
    tag = {"observed": "觀測資料", "synthetic": "合成測試資料", "simulated": "模擬資料",
           "unclassified": "資料性質待確認"}[args.data_kind]
    title = args.title
    x_name = f"{args.columns[0]} ({args.x_unit})"
    y_name = f"{args.columns[1]} ({args.y_unit})"
    label = args.label or args.columns[1]
    attribution = f"{tag} | {args.source}"
    chars = {ch for value in (title, x_name, y_name, label, attribution, "0123456789-+.,−") for ch in value if ch.isprintable()}
    preferred = (args.font,) if args.font else ("Noto Sans CJK TC", "Microsoft JhengHei", "PingFang TC", "MingLiU",
                                               "Noto Sans TC", "DejaVu Sans")
    font_path = None
    for font in preferred:
        try:
            candidate = font_manager.findfont(font_manager.FontProperties(family=[font]), fallback_to_default=False)
        except ValueError:
            continue
        glyphs = ft2font.FT2Font(candidate).get_charmap()
        if all(ord(ch) in glyphs for ch in chars):
            font_path = candidate
            break
    if font_path is None:
        return {"status": "UNVERIFIED", "reason": "找不到涵蓋圖中文字的字型，請安裝繁中字型或指定 --font"}
    if args.kind == "line":
        import numpy as np
        order = np.argsort(x, kind="stable")
        x, y = x[order], y[order]
    with matplotlib.rc_context({"font.family": [font], "svg.fonttype": "none", "pdf.fonttype": 42,
                               "axes.formatter.use_mathtext": False, "text.parse_math": False}):
        fig, axis = plt.subplots(figsize=(7.5, 4.7), layout="constrained")
        try:
            if args.kind == "scatter":
                axis.scatter(x, y, label=label, s=22, color="#126783")
            else:
                axis.plot(x, y, label=label, linewidth=1.5, color="#126783")
            axis.set_title(title)
            axis.set_xlabel(x_name)
            axis.set_ylabel(y_name)
            axis.legend(frameon=False, loc="best")
            axis.grid(alpha=.23)
            fig.supxlabel(attribution, fontsize=9)
            buffer = io.BytesIO()
            fig.savefig(buffer, dpi=args.dpi, format=fmt)
        finally:
            plt.close(fig)
    data = buffer.getvalue()
    path = save(output, data, args.workspace)
    return {"status": "PASS", "output": path, "sha256": sha(data), "input_sha256": digest, "source": args.source,
            "data_kind": args.data_kind, "font": font, "glyph_coverage": "PASS", "dpi": args.dpi, "n": len(x),
            "software": {name: version(name) for name in ("matplotlib", "pandas", "numpy")},
            "script_sha256": sha(Path(__file__).read_bytes()), "random_seed": None,
            "parameters": {"kind": args.kind, "title": title, "columns": args.columns, "units": [args.x_unit, args.y_unit],
                           "label": label, "sheet": args.sheet, "variable": args.variable}}


def setup(parser):
    data_arguments(parser)
    parser.add_argument("--kind", choices=("scatter", "line"), default="scatter")
    parser.add_argument("--columns", nargs=2, required=True)
    for name in ("title", "x-unit", "y-unit", "source"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--label")
    parser.add_argument("--font")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--out", type=Path, required=True)


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
