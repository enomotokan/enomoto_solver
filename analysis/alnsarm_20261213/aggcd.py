#!/usr/bin/env python3
"""ALNSARM の測り直し (cd) の集計。res_cd*_600.jsonl を読み、def と cd (ENOMOTO_MIP_ALNS_ARMS=cd) を (問題, スレッド) ごとに比べる。
前回 (res_s*_600.jsonl の def と a=cdlpm) の同じ組も並べる。agg.py の lit・arms・sense_of・pint を使う。

使い方: cd analysis/alnsarm_20261213 && python3 aggcd.py [種 ...] (既定 1。種 1 は res_cd0/cd1_600、種 2 は res_cd0s2/cd1s2_600。
種を 2 つ以上渡すと、組ごとに種で足し合わせた PI と、種ごとの勝ち負けの和も出す)
"""
import glob, json, math, sys
from collections import defaultdict
from agg import lit, arms, sense_of, pint

TL = 600.0
CD_NEW = ["crossover", "dins"]


def rows(pat):
    out = []
    for f in sorted(glob.glob(pat)):
        for l in open(f):
            r = json.loads(l)
            res = r.get("result") or {}
            o = lit(res.get("objective"))
            out.append(dict(problem=r["problem"], cfg=r["cfg"], file=f, at=r.get("at"), status=res.get("status", "crash"),
                            obj=o if isinstance(o, (int, float)) and math.isfinite(o) else None, bound=lit(res.get("bound")),
                            time=lit(res.get("time")), trace=lit(res.get("trace")) or [], arms=arms(r.get("alns")),
                            rss=r.get("max_rss_mb", 0)))
    return out


def better(a, b, sense):
    """a が b より良いなら 1、悪いなら -1、同じなら 0 (None は解なし)"""
    if a is None and b is None:
        return 0
    if a is None:
        return -1
    if b is None:
        return 1
    if abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b)):
        return 0
    return 1 if sense * (b - a) > 0 else -1


def files(seed):
    return "res_cd[01]_600.jsonl" if seed == 1 else f"res_cd[01]s{seed}_600.jsonl"


def main(seed):
    print(f"== 種 {seed}")
    new = defaultdict(dict)
    for r in rows(files(seed)):
        cfg, th = r["cfg"].rsplit("_", 1)
        new[(r["problem"], th)][cfg] = r
    old = defaultdict(dict)
    for r in rows("res_s*_600.jsonl"):
        cfg, th = r["cfg"].rsplit("_", 1)
        old[(r["problem"], th)][cfg] = r
    cnt = defaultdict(lambda: defaultdict(int))
    pis = defaultdict(lambda: [0.0, 0.0, 0])
    lines = []
    armsum = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for key in sorted(new):
        p, th = key
        d, c = new[key].get("def"), new[key].get("cd")
        if not (d and c):
            cnt[th]["片腕だけ"] += 1
            continue
        for k, v in c["arms"].items():
            armsum[th][k][0] += v[0]; armsum[th][k][1] += v[1]
        if "crash" in (d["status"], c["status"]):
            cnt[th]["crash"] += 1
        if sum(c["arms"].get(k, [0])[0] for k in CD_NEW) == 0:
            cnt[th]["比べになっていない"] += 1
        sense = sense_of([d, c])
        if d["status"] == "optimal" and c["status"] == "optimal":
            r = c["time"] / max(d["time"], 1e-9)
            tag = "両方 optimal, cd が速い (<1/1.2)" if r < 1 / 1.2 else ("両方 optimal, cd が遅い (>1.2 倍)" if r > 1.2 else "両方 optimal, 同じくらい")
            cnt[th][tag] += 1
            lines.append(f"   {p} {th} optimal/optimal 時間 {d['time']:.0f}/{c['time']:.0f} 秒")
            continue
        b = better(c["obj"], d["obj"], sense)
        if c["status"] == "optimal" and d["status"] != "optimal":
            b = max(b, 0)
        tag = {1: "cd が良い", -1: "cd が悪い", 0: "同じ"}[b]
        cnt[th][tag] += 1
        objs = [x["obj"] for x in (d, c) if x["obj"] is not None]
        best = (min if sense > 0 else max)(objs) if objs else None
        pd, pc = pint(d["trace"], TL, best, sense), pint(c["trace"], TL, best, sense)
        if pd is not None and pc is not None:
            s = pis[th]; s[0] += pd; s[1] += pc; s[2] += 1
        o = old.get(key, {})
        oo = f" | 前回 def {o['def']['obj']} / a {o['a']['obj']}" if "def" in o and "a" in o else ""
        am = " ".join(f"{k[:4]} {v[0]}/{v[1]}" for k, v in c["arms"].items())
        lines.append(f"   {p} {th} {d['status']}/{c['status']} {d['obj']}/{c['obj']} PI {pd if pd is None else round(pd, 1)}/{pc if pc is None else round(pc, 1)} [{tag}] | cd の腕 {am}{oo}")
    for th in sorted(cnt):
        s = pis[th]
        print(f"-- {th}: " + ", ".join(f"{k} {v}" for k, v in sorted(cnt[th].items())) + f" | PI 合計 def {s[0]:.1f} / cd {s[1]:.1f} ({s[2]} 組)")
        print("   cd の腕 (calls/improved): " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in armsum[th].items()))
    print("-- 組ごと (def/cd)")
    print("\n".join(lines))
    return cnt, pis


if __name__ == "__main__":
    seeds = [int(x) for x in sys.argv[1:]] or [1]
    tot = defaultdict(lambda: defaultdict(int))
    tpi = defaultdict(lambda: [0.0, 0.0, 0])
    for sd in seeds:
        cnt, pis = main(sd)
        for th in cnt:
            for k, v in cnt[th].items():
                tot[th][k] += v
            for i in range(3):
                tpi[th][i] += pis[th][i]
    if len(seeds) > 1:
        print(f"== 種 {','.join(map(str, seeds))} の和")
        for th in sorted(tot):
            s = tpi[th]
            print(f"-- {th}: " + ", ".join(f"{k} {v}" for k, v in sorted(tot[th].items())) + f" | PI 合計 def {s[0]:.1f} / cd {s[1]:.1f} ({s[2]} 組・種)")
