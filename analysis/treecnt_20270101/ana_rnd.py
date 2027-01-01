"""丸めた式の集計: python3 ana_rnd.py [jsonl]。一番 = 両側の伸びの積が最大"""
import collections, json, lzma, math, statistics as st, sys
from probs import GROUP
pr = lambda e: math.sqrt(max(e[1], 1e-6) * max(e[2], 1e-6)); hit = []; typ = collections.Counter(); print("| 問題 | 群 | 節 | 丸めの候補 (中央値) | 1.1 倍以上 | 1.5 倍以上 | 1.5 倍以上 (小さい側) | 伸び 全種類 → 丸め込み (積の根、中央値 %) | 丸めが勝つ節の式の形 | 非零 (中央値、元の行) | 係数の最大 |\n|" + "---|" * 11)
for r in map(json.loads, (open(sys.argv[1]) if len(sys.argv) > 1 else lzma.open("gub_rnd.jsonl.xz", "rt"))):
    N = r.get("nodes") or []; c = [0, 0, 0]; f = collections.Counter(); nz = []; A, B = [], []
    for v in N:
        a = [e for e in v["mix"] if not e[0].startswith("丸め/")]; b = [e for e in v["mix"] if e[0].startswith("丸め/")]; x = max(a, key=pr); y = max(b, key=pr) if b else None; A.append(100 * pr(x)); B.append(max(100 * pr(x), 100 * pr(y) if y else 0))
        ok = y is not None and pr(y) >= 0.005; q = pr(y) / pr(x) if ok else 0; c[0] += q >= 1.1; c[1] += q >= 1.5; c[2] += ok and min(y[1:3]) >= 1.5 * max(min(x[1:3]), 1e-6) and min(y[1:3]) >= 0.005 and q >= 1
        t = y[0].split("/") if ok and q > 1.0001 else None; k = t[1] if t else {"D": "GMI の離接", "列": "列"}.get(x[0], "ほかの今の種類"); typ[k] += 1 / len(N)
        if t: f[t[1]] += 1; nz.append((int(t[2]), int(t[3]), int(t[4])))
    if not N: continue
    p = r["problem"]; n = len(N); hit += [p] * (c[1] >= 0.2 * n and n >= 5); m = lambda i: f"{st.median(z[i] for z in nz):.0f}" if nz else "—"
    print(f"| {p} | {GROUP[p]} | {n} | {st.median(v['nrnd'] for v in N):.0f} | {100 * c[0] / n:.0f}% | {100 * c[1] / n:.0f}% | {100 * c[2] / n:.0f}% | {st.median(A):.2f} → {st.median(B):.2f} | {dict(f) or '—'} | {m(0)} / {m(1)} | {m(2)} |")
print("\n1.5 倍以上の節が 2 割以上ある問題 (5 節以上):", len(hit), hit, "対照でない", sum(GROUP[p] != "対照" for p in hit)); z = sum(typ.values()); print("一番の式の形 (問題ごとに平均、%):", {k: round(100 * v / z, 1) for k, v in typ.most_common()})
