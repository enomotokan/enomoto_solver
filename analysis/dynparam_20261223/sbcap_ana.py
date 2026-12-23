"""試作 H (a) `ENOMOTO_MIP_SBCAPLB` の比べの集計 (sbiter.md の 5 節)。python3 sbcap_ana.py
読むもの: res_sbcap_FinV.jsonl (札 def・a、1T は当たる 28 問 × 種 1・2、4T は 10 問 × 種 1・2) と res_sbcap_t4_H7if.jsonl (4T の残り 18 問 × 種 1・2)。
比 = (a 秒 + 10) / (def 秒 + 10) の相乗平均 (時間切れは 300 秒、README 4 節の形)。区間は問題で引き直す bootstrap (2000 回) の 2.5〜97.5%。
3 通りに出す (HEAD5 の指定):
- 動いた組: a の走りで反復の上限で止まった子が 1 本以上あった組 (道筋が変わりうる組) だけの比。
- 58 問に直した比: 動かなかった組と、当たらない 30 問 (FVQq の DYNCOUNT で sb_child_iterlim = 0) を比 1 として 58 問 × 種で平均。
- 道筋が同じ組を 1 とみた比: 当たる 28 問のうち、ノード数が def と同じで両方 optimal の組を 1 とし、ほかは測った比。
あわせて、道筋が同じ組 (ノード数が同じで両方 optimal) の測った比の散らばり (README 4 節の決まり: これより小さい差は得とも損とも言わない)。"""
import json, math, random, re
from pathlib import Path
D = Path(__file__).resolve().parent
TL = 300.0
R = {}
for f in ["res_sbcap_FinV.jsonl", "res_sbcap_t4_H7if.jsonl"]:
    for l in open(D / f):
        r = json.loads(l)
        if r["tag"] not in ("def", "a"):
            continue
        R[(r["threads"], r["problem"], r["seed"], r["tag"])] = r


def t(res):
    return min(res.get("time") or TL, TL) if res["status"] in ("optimal", "infeasible") else TL


def capped(r):
    m = re.search(r"capped children (\d+)", r.get("sbcaplb") or "")
    return int(m.group(1)) if m else 0


def gm(x):
    return math.exp(sum(math.log(v) for v in x) / len(x))


def boot(byp):
    ps = list(byp)
    v = []
    for _ in range(2000):
        s = [x for p in random.choices(ps, k=len(ps)) for x in byp[p]]
        v.append(gm(s))
    v.sort()
    return v[50], v[1949]


random.seed(1)
NPROB = 58
out = ["| スレッド | 組 | 動いた組 | 動いた組の比 [95%] | 58 問に直した比 [95%] | 道筋が同じ組を 1 とみた比 [95%] | 道筋が同じ組の比の散らばり (組・最小〜最大) | 解けた def / a |",
       "|---|---|---|---|---|---|---|---|"]
rows = []
for T in (1, 4):
    pairs = [(p, s) for (th, p, s, tag) in R if th == T and tag == "def" and (th, p, s, "a") in R]
    mv, all58, same1, noise = {}, {}, {}, []
    solved = [0, 0]
    seeds = sorted({s for _, s in pairs})
    for p, s in sorted(pairs):
        d, a = R[(T, p, s, "def")], R[(T, p, s, "a")]
        rd, ra = d["result"], a["result"]
        q = (t(ra) + 10) / (t(rd) + 10)
        solved[0] += rd["status"] == "optimal"
        solved[1] += ra["status"] == "optimal"
        same = rd["status"] == ra["status"] == "optimal" and rd.get("nodes") == ra.get("nodes")
        if same:
            noise.append(q)
        moved = capped(a) > 0
        if moved:
            mv.setdefault(p, []).append(q)
        all58.setdefault(p, []).append(q if moved else 1.0)
        same1.setdefault(p, []).append(1.0 if same else q)
        rows.append((T, p, s, rd["status"], t(rd), rd.get("nodes"), ra["status"], t(ra), ra.get("nodes"), capped(a), q))
    # 当たらない問題 (比 1) を 58 問まで足す
    for k in range(NPROB - len(all58)):
        all58[f"_nohit{k}"] = [1.0] * len(seeds)
    f = lambda byp: f"{gm([x for v in byp.values() for x in v]):.3f} [{boot(byp)[0]:.3f}, {boot(byp)[1]:.3f}]" if byp else ""
    nz = f"{len(noise)}・{min(noise):.2f}〜{max(noise):.2f}" if noise else "0"
    out.append(f"| {T}T | {len(pairs)} | {sum(len(v) for v in mv.values())} | {f(mv)} | {f(all58)} | {f(same1)} | {nz} | {solved[0]} / {solved[1]} |")
out += ["", "| スレッド | 問題 | 種 | def | a | 止まった子 (a) | 比 |", "|---|---|---|---|---|---|---|"]
for T, p, s, sd, td, nd, sa, ta, na, c, q in rows:
    if abs(math.log(q)) >= math.log(1.2):
        out.append(f"| {T}T | {p} | {s} | {sd} {td:.1f} 秒 ({nd}) | {sa} {ta:.1f} 秒 ({na}) | {c} | {q:.2f} |")
print("\n".join(out))
