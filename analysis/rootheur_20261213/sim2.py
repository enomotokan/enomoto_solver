"""ROOTHEUR_ALLOC の止める規則の代わりの形を rh_t1.jsonl で机上に比べる: python sim2.py [種の数]
v: 手間あたりの成果の率を共有の Gamma 事後で見る。ヒューリスティクス λ_h ~ Gamma(1+成果の和, 1+使った秒/根LP秒)、
   木 λ_t ~ Gamma(1, 1) (根 LP 1 回分の手間あたり、同じ事前)。抽出で λ_t > λ_h なら残りを飛ばす。
w: 腕ごとの Beta(1+成果, 1+回数−成果) ÷ その腕の 1 回の秒 (未試行の腕はそれまでの平均の秒、それもなければ根 LP 秒)。
   残りの腕の最良の抽出が木の抽出 (Beta(1,1) ÷ 根 LP 秒) に負けたら止める。
共通: 1 本も試さないうちは止めない (n=0 の扱いは試作と同じ)。"""
import json, math, random, re, sys
from pathlib import Path
from sim import rows, gain  # noqa  (sim.py の読み込みを使う)
NS = int(sys.argv[1]) if len(sys.argv) > 1 else 200

def run(rule):
    saved = lf_all = lg_all = 0.0; per = {}
    for p, lp, seq, tot in rows:
        sv = lf = lg = 0.0
        for k in range(NS):
            rng = random.Random(hash((p, k, rule)) & 0xffffffff)
            stop = None; G = T = 0.0; seen = {}
            for i, (nm, s, gg, f) in enumerate(seq):
                if i > 0:
                    if rule == "v":
                        lh = rng.gammavariate(1 + G, 1.0) / (1 + T / lp)
                        lt = rng.gammavariate(1, 1.0)
                        st = lt > lh
                    else:
                        cav = T / i
                        best = -1e300
                        for nm2, s2, _, _ in seq[i:]:
                            n2, g2, t2 = seen.get(nm2, (0, 0.0, 0.0))
                            c2 = t2 / n2 if n2 else cav
                            x = rng.betavariate(1 + g2, 1 + n2 - g2) / max(c2, 1e-3)
                            best = max(best, x)
                        st = rng.betavariate(1, 1) / lp > best
                    if st: stop = i; break
                G += gg; T += s
                n2, g2, t2 = seen.get(nm, (0, 0.0, 0.0)); seen[nm] = (n2 + 1, g2 + gg, t2 + s)
            if stop is not None:
                rest = seq[stop:]
                sv += sum(x[1] for x in rest)
                lf += any(x[3] for x in rest) and not any(x[3] for x in seq[:stop])
                lg += sum(x[2] for x in rest)
        per[p] = (sv / NS, lf / NS, lg / NS, tot, lp)
        saved += sv / NS; lf_all += lf / NS; lg_all += lg / NS
    return saved, lf_all, lg_all, per

tot_all = sum(t for *_, t in rows)
gain_all = sum(x[2] for _, _, seq, _ in rows for x in seq)
for rule in ("v", "w"):
    sv, lf, lg, per = run(rule)
    print(f"[{rule}] 飛ばす期待 {sv:.1f}/{tot_all:.1f} 秒 ({100*sv/tot_all:.0f}%)、初解を失う期待 {lf:.2f}/4 問、失う成果 {lg:.2f}/{gain_all:.2f}")
    for p in ("swath1", "physiciansched6-2", "wachplan", "drayage-25-23", "app1-2", "neos-860300", "qiu", "pk1", "irish-electricity", "bab2", "neos-3216931-puriri", "germanrr", "roll3000", "trento1"):
        if p in per:
            a = per[p]; print(f"   {p}: 計 {a[3]:.1f} 秒 根LP {a[4]:.2f} 飛ばす {a[0]:.1f} 初解を失う {a[1]:.2f} 失う成果 {a[2]:.2f}")
