"""LEAFROW の切 (off)・入 (on) の比べ。使い方: python3 analysis/leafrow_20261229/summ20.py [res20.jsonl] [スレッド]"""
import json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent
TH = int(sys.argv[2]) if len(sys.argv) > 2 else 4
R = {}
for l in (D / (sys.argv[1] if len(sys.argv) > 1 else "res20.jsonl")).read_text().splitlines():
    r = json.loads(l)
    p, t, tl, s, a = r["key"]
    if t == TH:
        R.setdefault(p, {}).setdefault(s, {})[a] = (r, tl)
FIN = ("optimal", "infeasible")
sec = lambda e: e[0]["res"]["time"] if e[0]["res"]["status"] in FIN else e[1]  # noqa: E731
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v))  # noqa: E731
lf = lambda e, k: sum(x.get(k, 0) for x in e[0]["lcgthread"])  # noqa: E731
rw = lambda e, k: sum(x.get(k, 0) for x in e[0]["rows"])  # noqa: E731
tot, sv, W, bad = {}, [0, 0], {"下界": [0, 0, 0], "解": [0, 0, 0]}, []
print("| 問題 | 秒 切 (種ごと) | 秒 入 | (秒+10) の比 | 下界 (入が良い/悪い) | 解 (良い/悪い) | 葉の LP 切 → 入 | 葉の行の矛盾 / 締め | 行の秒 / LCG の秒 |")
print("|---|---|---|---|---|---|---|---|---|")
for p, ss in R.items():
    pr = [(s, d["off"], d["on"]) for s, d in sorted(ss.items()) if "off" in d and "on" in d]
    if not pr:
        continue
    q = [(sec(b) + 10) / (sec(a) + 10) for _, a, b in pr]
    tot[p] = gm(q)
    bd, ob = [0, 0], [0, 0]
    for _, a, b in pr:
        fa, fb = (x[0]["res"]["status"] in FIN for x in (a, b))
        sv[0] += fa; sv[1] += fb
        za, zb, la, lb = a[0]["res"]["objective"], b[0]["res"]["objective"], a[0]["res"]["bound"], b[0]["res"]["bound"]
        if a[0]["rc"] != 0 or b[0]["rc"] != 0:
            bad.append((p, _, "rc", a[0]["rc"], b[0]["rc"]))
        if fa and fb and (za is None) != (zb is None) or fa and fb and za is not None and abs(za - zb) > 1e-6 * max(1, abs(za)):
            bad.append((p, _, za, zb))
        # 向き: 下界 <= 解 なら最小化 (両方の走の分かる方から)
        sg = next((1 if z >= l else -1 for z, l in ((za, la), (zb, lb)) if z is not None and l is not None and z != l), 1)
        if fa and fb:
            continue
        for v, u, w, o in ((la, lb, sg, "下界"), (za, zb, -sg, "解")):
            if v is None or u is None:
                k = 2 if v is None and u is None else (0 if v is None else 1)
            else:
                e = w * (u - v) / max(1e-9, abs(v), abs(u))
                k = 0 if e > 1e-6 else 1 if e < -1e-6 else 2
            W[o][k] += 1
            if k < 2:
                (bd if o == "下界" else ob)[k] += 1
    f = lambda i: " ".join("—" if x[i][0]["res"]["status"] not in FIN else f"{x[i][0]['res']['time']:.1f}" for x in pr)  # noqa: E731
    print(f"| {p} | {f(1)} | {f(2)} | {tot[p]:.3f} | {bd[0]}/{bd[1]} | {ob[0]}/{ob[1]} | {sum(lf(a, 'leaf_lps') for _, a, b in pr)} → {sum(lf(b, 'leaf_lps') for _, a, b in pr)} | {sum(rw(b, 'conflicts') for _, a, b in pr)} / {sum(rw(b, 'tightened') for _, a, b in pr)} | {sum(rw(b, 'secs') for _, a, b in pr):.1f} / {sum(lf(b, 'lcg_secs') for _, a, b in pr):.0f} |")
v = list(tot.values())
g = random.Random(1)
B = sorted(gm(g.choices(v, k=len(v))) for _ in range(10000))
print(f"\n{len(v)} 問の比 {gm(v):.4f} [95% {B[250]:.4f}, {B[9749]:.4f}]、解けた数 切 {sv[0]} → 入 {sv[1]}")
print("解けない組の 入が良い・悪い・同じ:", W, " 誤り・食い違い:", bad)
for s in sorted({s for d in R.values() for s in d}):
    q = [(sec(d[s]["on"]) + 10) / (sec(d[s]["off"]) + 10) for d in R.values() if s in d and len(d[s]) == 2]
    print(f"種 {s}: {gm(q):.4f} ({len(q)} 問)")
