"""比較先の HiGHS (highspy) の版を 1 行出し、そろえた版 (WANT) でなければ警告する (止めはしない)。

fuzz の台本 (scripts/mip_fuzz_*.py) が読み込んだときに呼ぶ。出力は標準エラーに 1 回だけ (結果の行を読む台本の邪魔をしない)。
- WANT は 1.16.1 (2026-12-10、親 HEAD5 の依頼・利用者の承認)。1.15.1 には前処理の誤りがある
  (fuzz_domcol 種 2880 で 5.959 を Optimal と返す。1.16.1 では正しく 5.6298)。1.16.0・1.16.1 には MIP の正しさの直しが多い。
- 違う版で回した fuzz の「食い違い」は、HiGHS の側の誤りのこともあるので、まず版を見ること。
"""
import sys

WANT = "1.16.1"
_done = False


def version() -> str:
    try:
        import importlib.metadata as m
        return m.version("highspy")
    except Exception:  # noqa: BLE001
        return "?"


def report() -> str:
    """版を標準エラーに 1 行出す (同じプロセスで 2 回目からは出さない)。版の文字列を返す。"""
    global _done
    v = version()
    if not _done:
        _done = True
        print(f"HIGHSPY: {v}", file=sys.stderr)
        if v != WANT:
            print(f"HIGHSPY: 警告: highspy が {WANT} でない ({v})。比較先の誤りで食い違いが出ることがある"
                  f" (pip install highspy=={WANT} でそろえる)", file=sys.stderr)
    return v
