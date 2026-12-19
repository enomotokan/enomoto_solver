"""試作 ENOMOTO_MIP_OBJRAT で目的の刻みが新しく (または粗く) 付く問題を数える (前処理の前の元の問題で、solver.rs の ObjLat::of_exact と
ObjLat::of_rational を Python で写したもの。暗黙の整数は数えず、整数列だけを整数部とする)。
使い方: python count_objrat.py 出力.jsonl 問題名... (MIPLIB から取って数え、取ったファイルは消す。.miplib_cache にあればそれを使う)
1 行 1 問: {problem, exact_s, rat_s, rat_width, new (試作の刻みが係数そのままの刻みより粗く、幅が刻みの半分より小さい), reason}"""
import json, math, os, sys, tempfile
from fractions import Fraction
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
import highspy  # noqa: E402


def decimal_parts(c):
    # Rust の `{:e}` (最短の 10 進表記) と同じく Python の repr を使う
    t = repr(float(c))
    f = Fraction(t)  # repr は最短の 10 進表記で、その値の Fraction の分母は 2^a 5^b
    k = 0
    while (f * 10 ** k).denominator != 1:
        k += 1
        if k > 18:
            return None
    return int(f * 10 ** k), k


def step_table(coefs):
    for mult in [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 100.0, 1000.0]:
        sc = [c * mult for c in coefs]
        if all(abs(s - round(s)) <= 1e-9 * max(s, 1.0) for s in sc):
            g = 0
            for s in sc:
                g = math.gcd(g, int(round(s)))
            if g > 0:
                return g / mult
    return None


def step_dec(coefs):
    ds = [decimal_parts(c) for c in coefs]
    if any(d is None for d in ds):
        return None
    kmax = max(k for _, k in ds)
    g = 0
    for m, k in ds:
        g = math.gcd(g, m * 10 ** (kmax - k))
    if g <= 0:
        return None
    s = g / 10 ** kmax
    return s if all(abs(c / s - round(c / s)) <= 1e-9 * max(abs(c / s), 1.0) for c in coefs) else None


def simplest(n1, d1, n2, d2):
    f = n1 // d1; r1 = n1 - f * d1
    if r1 == 0:
        return f, 1
    if (f + 1) * d2 <= n2:
        return f + 1, 1
    r2 = n2 - f * d2
    p, q = simplest(d2, r2, d1, r1)
    return f * p + q, p


def analyze(cost, lo, up, isint, offset):
    base, m, mm, coefs = offset, 0.0, 0.0, []
    cont = False
    for j, c in enumerate(cost):
        if c == 0.0:
            continue
        if lo[j] == up[j]:
            base += c * lo[j]
        elif isint[j]:
            coefs.append(abs(c))
        else:
            cont = True
            if not (math.isfinite(lo[j]) and math.isfinite(up[j])):
                return None, None, None, "continuous column with an infinite bound"
            a, b = c * lo[j], c * up[j]; m += min(a, b); mm += max(a, b)
    exact = None
    if coefs:
        s = step_table(coefs) or step_dec(coefs)
        slack = 1e-9 * (abs(m) + abs(mm) + abs(base) + 1.0)
        if s and (mm + slack) - m + slack < s * (1 - 1e-6):
            exact = s
    if cont:
        return exact, None, None, "costed continuous column"
    if not coefs:
        return exact, None, None, "no costed integer column"
    base, m, mm, fr = offset, 0.0, 0.0, []
    for j, c in enumerate(cost):
        if c == 0.0:
            continue
        if lo[j] == up[j]:
            base += c * lo[j]; continue
        if not (math.isfinite(lo[j]) and math.isfinite(up[j])):
            return exact, None, None, "integer column with an infinite bound"
        c15 = float(f"{abs(c):.14e}")
        num, k = decimal_parts(c15)
        d = 2 * 10 ** k
        a, b = simplest(2 * num - 1, d, 2 * num + 1, d)
        q = (-a if c < 0 else a) / b
        e = c - q
        x, y = e * lo[j], e * up[j]; m += min(x, y); mm += max(x, y)
        fr.append((-a if c < 0 else a, b))
    L = 1
    for _, b in fr:
        L = L // math.gcd(L, b) * b
    g = 0
    for a, b in fr:
        g = math.gcd(g, a * (L // b))
    s = g / L
    slack = 1e-9 * (abs(m) + abs(mm) + abs(base) + 1.0)
    width = (mm + slack) - m + slack
    return exact, s, width, ("" if width < 0.5 * s else "width >= half step")


def main():
    out = Path(sys.argv[1]); names = sys.argv[2:]
    done = set()
    if out.exists():
        done = {json.loads(l)["problem"] for l in out.read_text().splitlines() if l.strip()}
    tmp = Path(tempfile.mkdtemp(prefix="objrat_", dir=os.environ.get("TMPDIR_OBJRAT")))
    for p in names:
        if p in done:
            continue
        cached = WT / ".miplib_cache" / f"{p}.mps"
        try:
            mps = cached if cached.exists() else rb.fetch(p, tmp)
            h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(mps))
            lp = h.getLp()
            isint = [int(t) != 0 for t in lp.integrality_] if len(lp.integrality_) else [False] * lp.num_col_
            exact, s, width, reason = analyze(list(lp.col_cost_), list(lp.col_lower_), list(lp.col_upper_), isint, lp.offset_)
            new = bool(s is not None and not reason and (exact is None or s > exact * (1 + 1e-9)))
            row = {"problem": p, "exact_s": exact, "rat_s": s, "rat_width": width, "new": new, "reason": reason}
        except Exception as err:  # noqa: BLE001
            row = {"problem": p, "error": str(err)[:200]}
        finally:
            if not cached.exists():
                for f in tmp.glob(f"{p}.mps*"):
                    f.unlink()
        with open(out, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
