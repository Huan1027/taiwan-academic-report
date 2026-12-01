"""Load bounded, local research datasets without running scripts."""
import io
import json
import struct
import zlib
from pathlib import Path

from common import read, sha


def check_mat_compression(data):
    if data.startswith(b"MATLAB 7.3 MAT-file"):
        raise ValueError("MATLAB v7.3 請先匯出 CSV")
    # Level 5 files hold miCOMPRESSED blocks. Level 4 files have no compression.
    if len(data) < 128 or data[126:128] not in (b"IM", b"MI"):
        return
    endian = "<" if data[126:128] == b"IM" else ">"
    offset = 128
    budget = 96 * 1024**2
    while offset < len(data):
        if len(data) - offset < 8:
            raise ValueError("MATLAB 區塊標頭不完整")
        kind, size = struct.unpack_from(endian + "II", data, offset)
        start = offset + 8
        stop = start + size
        if kind not in (14, 15) or stop > len(data):
            raise ValueError("MATLAB 區塊大小或類型不支援")
        if kind == 15:
            decoder = zlib.decompressobj()
            for index in range(start, stop, 4096):
                out = decoder.decompress(data[index:min(index + 4096, stop)], min(budget + 1, 8 * 1024**2))
                budget -= len(out)
                if budget < 0 or decoder.unconsumed_tail:
                    raise ValueError("MATLAB 壓縮區塊超過解壓上限")
            if not decoder.eof or decoder.unused_data:
                raise ValueError("MATLAB 壓縮區塊不完整")
        offset = stop


def load_table(path, sheet=None, variable=None):
    import numpy as np
    import pandas as pd
    data = read(path)
    extension = Path(path).suffix.lower()
    if extension in (".csv", ".tsv"):
        frame = pd.read_csv(io.BytesIO(data), encoding="utf-8-sig",
                            sep="\t" if extension == ".tsv" else ",", nrows=100001)
    elif extension == ".xlsx":
        from ooxml import package
        package(data, ("[Content_Types].xml", "xl/workbook.xml"))
        frame = pd.read_excel(io.BytesIO(data), engine="openpyxl", sheet_name=sheet or 0, nrows=100001)
    elif extension == ".json":
        rows = json.loads(data)
        if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
            raise ValueError("JSON 需為非空物件列陣列")
        if any(isinstance(value, (dict, list)) for row in rows for value in row.values()):
            raise ValueError("巢狀 JSON 請先整理為表格")
        frame = pd.DataFrame.from_records(rows)
    elif extension == ".mat":
        from scipy.io import loadmat, whosmat
        if not variable:
            raise ValueError("MATLAB 結果需指定 --variable，v7.3 請先匯出 CSV")
        check_mat_compression(data)
        metadata = next((item for item in whosmat(io.BytesIO(data)) if item[0] == variable), None)
        if metadata is None or len(metadata[1]) != 2 or metadata[1][0] > 100000 or metadata[1][1] > 256:
            raise ValueError("MATLAB 變數須為可識別、有界的二維數值陣列")
        matrix = loadmat(io.BytesIO(data), variable_names=[variable], verify_compressed_data_integrity=True)[variable]
        if not isinstance(matrix, np.ndarray) or matrix.dtype.kind not in "iuf":
            raise ValueError("MATLAB 變數須為實數陣列")
        frame = pd.DataFrame(matrix)
    else:
        raise ValueError("支援 CSV、TSV、XLSX、JSON 與 MATLAB v4–v7.2 數值矩陣")
    if frame.empty or len(frame) > 100000 or len(frame.columns) > 256:
        raise ValueError("資料上限為 100,000 列與 256 欄且須非空")
    frame.columns = [str(name) for name in frame.columns]
    if not frame.columns.is_unique:
        raise ValueError("欄名須唯一")
    return frame, sha(data)


def data_arguments(parser):
    parser.add_argument("input", type=Path)
    parser.add_argument("--sheet")
    parser.add_argument("--variable")
    parser.add_argument("--data-kind", choices=("observed", "synthetic", "simulated", "unclassified"),
                        default="unclassified", help="使用者聲明的資料性質")


def pair(frame, columns, *, independent=False):
    import numpy as np
    if not columns or len(columns) != 2 or len(set(columns)) != 2:
        raise ValueError("分析需要兩個不同的數值欄位")
    if any(key not in frame.columns for key in columns):
        raise ValueError("指定欄位不存在")
    cleaned = frame[list(columns)].select_dtypes(include="number")
    if len(cleaned.columns) != 2:
        raise ValueError("分析欄位需為數值")
    cleaned = cleaned.replace([np.inf, -np.inf], np.nan)
    if independent:
        return (cleaned[columns[0]].dropna().to_numpy(dtype=float),
                cleaned[columns[1]].dropna().to_numpy(dtype=float))
    return cleaned.dropna().to_numpy(dtype=float).T


def finite(value):
    import math
    return float(value) if math.isfinite(value) else None
