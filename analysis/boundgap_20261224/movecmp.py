"""停滞の判定で (b) 小数の列の数と (c) 解の動き (HiGHS と同じならした値) のどちらが「また伸び出す」を当てるか (HEAD5 の依頼 12-24)。
python3 movecmp.py <ログ...>   (停滞の上限を外した腕 st_a / st_b のログ。CUTMOVE と CUTFRAC の行が要る)
決めたこと (走る前):
- 止まった時点 = 最初の根で、ラウンドの伸びが相対 1e-4 以下 (今の停滞と同じ尺度) の初めての続き 3 ラウンドの終わり。1 問 1 票 (最初の 1 回だけ)。
- (b) 動いていた = その 3 ラウンドの前より小数の列が減った。(c) 動いていた = ならした値がその 3 ラウンドの前より増えた (しきいなし)。
- その後伸びた = 止まった時点からループの終わりまでに、相対 1e-4 を超える伸びのラウンドが 1 回でもあった。
参考に、全部の停滞の始まり (1 問で何回も) の数も出す。"""
import json, re, sys
from pathlib import Path
from logparse import _open
MV = re.compile(r"CUTMOVE round (\d+) obj (\S+) dist (\S+) step (\S+) progress (\S+) smooth (\S+)")
FR = re.compile(r"CUTFRAC round (\d+) obj (\S+) nfrac (\d+)")
W = 3


def rounds(f):
    d = {}; fr = {}
    for l in _open(f):
        if l.startswith("CUTSTOP") and d: break
        if m := MV.match(l): d[int(m[1])] = (float(m[2]), float(m[6]))
        elif m := FR.match(l): fr[int(m[1])] = int(m[3])
    return [(k, *d[k], fr[k]) for k in sorted(d) if k in fr]  # (ラウンド, 目的, ならした値, 小数の列)


def events(R):
    out = []; run = 0
    g = [None] + [(b[1] - a[1]) / max(1.0, abs(a[1]), abs(b[1])) for a, b in zip(R, R[1:])]
    for i in range(1, len(R)):
        run = run + 1 if g[i] <= 1e-4 else 0
        if run == W and i + 1 < len(R):
            a, b = R[i - W], R[i]
            out.append((b[0], b[3] < a[3], b[2] > a[2], any(x > 1e-4 for x in g[i + 1:]), len(R) - 1 - i))
    return out


if __name__ == "__main__":
    T = {"b": [[0, 0], [0, 0]], "c": [[0, 0], [0, 0]]}; A = {"b": [[0, 0], [0, 0]], "c": [[0, 0], [0, 0]]}
    print("| 問題 | ラウンド数 | 最初の停滞 | (b) 小数の列が減った | (c) 解が動いた | その後 | 残りのラウンド |\n|---|---|---|---|---|---|---|")
    for f in sys.argv[1:]:
        R = rounds(f); E = events(R); n = Path(f).name.split("_", 2)[-1].replace("_ours.log.gz", "")
        if not E: print(f"| {n} | {len(R)} | 停滞なし | | | | |"); continue
        k, b, c, later, left = E[0]
        print(f"| {n} | {len(R)} | {k} | {'動' if b else '止'} | {'動' if c else '止'} | {'伸びた' if later else '伸びず'} | {left} |")
        T["b"][not b][not later] += 1; T["c"][not c][not later] += 1
        for _, b, c, later, _ in E: A["b"][not b][not later] += 1; A["c"][not c][not later] += 1
    for nm, X in (("1 問 1 票", T), ("全部の停滞", A)):
        for key in "bc":
            x = X[key]; tot = sum(map(sum, x))
            print(f"{nm} ({key}): 動→伸びた {x[0][0]}・動→伸びず {x[0][1]}・止→伸びた {x[1][0]}・止→伸びず {x[1][1]}  当たり {x[0][0] + x[1][1]}/{tot}")
