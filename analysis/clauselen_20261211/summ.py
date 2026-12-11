#!/usr/bin/env python3
"""CLAUSELEN の計測 (run.py の res_<組>.jsonl) をまとめる。リポジトリの根から:
    python3 analysis/clauselen_20261211/summ.py [組 ...]   (既定 lp1 lp4 p1 p4 のうちあるもの)
- 組ごと: 腕 (def / lt) の解けた数・時間の比 (lt / def、時間切れは制限時間、+1 秒の幾何平均)・答えの食い違い・
  片方だけ解けた (問題, 種)・比の大きい問題。
- lt の回の CLAUSELEN の行を足し合わせる: 向き (lcg->tree / tree->lcg) ごと、長さの区切りごとの
  渡した / 落とした・受け手の溜めでの [入れた 文字 調べられた 使われた]・受け手が自分で学んだ節の [入れた 調べられた 使われた]、
  選んだ上限の回数。tree->lcg は送りの行 (候補・Global・確かめの秒・送った・1T で足せた) も。
- noswot・bnatt500 は種ごとに時間と上限の移り (hist の頭) を出す。
"""
import collections
import json
import math
import re
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
SETS = sys.argv[1:] or [s for s in ("lp1", "lp4", "p1", "p4") if (D / f"res_{s}.jsonl").exists()]
CLS = re.compile(r"(\d+):(\d+)/(\d+);(\d+) (\d+) (\d+) (\d+)\|(\d+) (\d+) (\d+)")
HEAD = re.compile(r"CLAUSELEN (\S+): cap_now (-?\d+) decisions (\d+) caps \[([^\]]*)\] class\(.*?\) \[(.*?)\] hist \[(.*)")
SEND = re.compile(r"CLAUSELEN tree->lcg send: candidates (\d+) global (\d+) check ([\d.]+)s sent (\d+) added_1T (\d+)")
WATCH = ("noswot", "bnatt500")


def solved(r):
    return r.get("status") in ("optimal", "infeasible")


def tcap(r, tl):
    return min(r.get("time", tl), tl) if solved(r) else tl


def one(s):
    rows = [json.loads(l) for l in open(D / f"res_{s}.jsonl")]
    tl = rows[0]["tl"]
    by = collections.defaultdict(dict)
    for r in rows:
        by[(r["problem"], r["seed"])][r["arm"]] = r["result"] or {}
    print(f"== {s} ({len(rows)} 本, {tl} 秒)")
    nsol = collections.Counter()
    bad, only, lr = [], [], []
    per = collections.defaultdict(list)
    for (p, seed), v in sorted(by.items()):
        for a, x in v.items():
            nsol[a] += solved(x)
        if "def" not in v or "lt" not in v:
            continue
        a, b = v["def"], v["lt"]
        if a.get("status") == "optimal" and b.get("status") == "optimal" and abs(a["objective"] - b["objective"]) > 1e-6 * max(1.0, abs(a["objective"])):
            bad.append((p, seed, a["objective"], b["objective"]))
        if {a.get("status"), b.get("status")} >= {"optimal", "infeasible"}:
            bad.append((p, seed, a.get("status"), b.get("status")))
        ta, tb = tcap(a, tl), tcap(b, tl)
        lr.append(math.log((tb + 1) / (ta + 1)))
        per[p].append((ta, tb))
        if solved(a) != solved(b):
            only.append((p, seed, round(ta, 1), round(tb, 1)))
    print(f"  解けた: {dict(nsol)}  lt/def 幾何平均 (+1 秒): {math.exp(sum(lr) / max(1, len(lr))):.3f}  食い違い: {bad or 'なし'}")
    print(f"  片方だけ解けた (問題, 種, def 秒, lt 秒): {only or 'なし'}")
    big = []
    for p, v in per.items():
        g = math.exp(sum(math.log((tb + 1) / (ta + 1)) for ta, tb in v) / len(v))
        if g < 0.67 or g > 1.5:
            big.append((round(g, 2), p, [round(ta, 1) for ta, _ in v], [round(tb, 1) for _, tb in v]))
    print("  比が 1.5 倍を超える問題 (比, 問題, def の秒, lt の秒):")
    for x in sorted(big):
        print(f"    {x}")
    # CLAUSELEN の行の足し合わせ
    agg = {}
    caps = collections.defaultdict(collections.Counter)
    send = [0, 0, 0.0, 0, 0]
    for r in rows:
        if r["arm"] != "lt":
            continue
        for l in (r["result"] or {}).get("lines", []):
            m = HEAD.search(l)
            if m:
                d = agg.setdefault(m.group(1), collections.defaultdict(lambda: [0] * 9))
                for c in CLS.finditer(m.group(5)):
                    k = int(c.group(1))
                    for i in range(9):
                        d[k][i] += int(c.group(i + 2))
                for kv in m.group(4).split():
                    k, n = kv.split(":")
                    caps[m.group(1)][int(k)] += int(n)
            m = SEND.search(l)
            if m:
                for i in range(5):
                    send[i] += float(m.group(i + 1)) if i == 2 else int(m.group(i + 1))
    for name, d in agg.items():
        print(f"  CLAUSELEN {name} (lt の回の和): 選んだ上限の回数 {dict(sorted(caps[name].items()))}")
        print("    区切り(長さ) 渡した 落とした | 受け手: 入れた 文字 調べられた 使われた 使われた/万調べ | 受け手自身: 入れた 調べられた 使われた 使われた/万調べ")
        for k in sorted(d):
            v = d[k]
            lo, hi = (1, 1) if k == 0 else (2 ** (k - 1) + 1, 2 ** k)
            rr = 1e4 * v[5] / v[4] if v[4] else float("nan")
            ro = 1e4 * v[8] / v[7] if v[7] else float("nan")
            print(f"    {k:2d} ({lo}-{hi}) {v[0]:8d} {v[1]:8d} | {v[2]:8d} {v[3]:10d} {v[4]:12d} {v[5]:9d} {rr:8.2f} | {v[6]:8d} {v[7]:12d} {v[8]:9d} {ro:8.2f}")
    if send[0]:
        print(f"  tree->lcg 送り (和): 候補 {send[0]} Global {send[1]} 確かめ {send[2]:.2f} 秒 送った {send[3]} 1T で足せた {send[4]}")
    for p in WATCH:
        ks = sorted(k for k in by if k[0] == p)
        if not ks:
            continue
        print(f"  {p}:")
        for k in ks:
            v = by[k]
            a, b = v.get("def", {}), v.get("lt", {})
            line = f"    種 {k[1]}: def {a.get('status')} {a.get('time', 0):.1f}s n{a.get('nodes')} / lt {b.get('status')} {b.get('time', 0):.1f}s n{b.get('nodes')}"
            print(line)
            for l in b.get("lines", []):
                m = HEAD.search(l)
                if m:
                    print(f"      {m.group(1)}: cap_now {m.group(2)} 決めた {m.group(3)} 上限 [{m.group(4)}] 移り [{m.group(6)[:160]}]")


for s in SETS:
    one(s)
