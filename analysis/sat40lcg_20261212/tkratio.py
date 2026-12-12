"""LCGTK の行 (LCG の 1 回ごと) から、手間の秒 (src/ticks.rs の既定の重み、LCGTKX 入) と壁時計の秒を比べる。使い方: tkratio.py ログ..."""
import re, sys
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
LW = [2.843, 0.809, 1018.0, 121.0, 1.826, 7.545, 10.1, 4.988, -3.48, 2927.0, -1.994, -1.44, 9.252, 13.364, float(__import__("os").environ.get("W_LUB", "1.994"))]  # 14 = lub (LCGLUB、0 で前の数え)
for f in sys.argv[1:]:
    rows = []
    for l in open(f, errors="replace"):
        m = re.match(r"LCGTK: wall (\S+) raw \[(.*?)\] lx \[(.*?)\]", l)
        if m:
            raw = list(map(int, m[2].split(","))); lx = list(map(int, m[3].split(",")))
            tk = (sum(w * r for w, r in zip(W, raw)) + sum(w * x for w, x in zip(LW, lx))) * 1e-9
            lpw = (W[7] * raw[7] + W[8] * raw[8] + LW[10] * lx[10] + LW[11] * lx[11]) * 1e-9  # LU の部分 (木の重み + LCG の差)
            rows.append((float(m[1]), tk, lpw, raw[7]))
    sw = sum(r[0] for r in rows); st = sum(r[1] for r in rows)
    big = [r for r in rows if r[0] > 1]
    print(f"{f}: LCG の回 {len(rows)}、壁時計 {sw:.1f} 秒、手間 {st:.1f} 秒 (比 {st / sw:.2f})")
    for w, t, lu, r7 in sorted(big, reverse=True):
        print(f"  壁時計 {w:7.2f}  手間 {t:6.2f} (比 {t / w:.2f})  うち LU {lu:6.2f} (生 {r7:.2e})")
