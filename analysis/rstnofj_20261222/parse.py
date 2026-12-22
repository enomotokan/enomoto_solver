#!/usr/bin/env python3
"""RSTNOFJ の確かめ (README) の集計。res_*.jsonl と logs/ から:
- 組 (問題, 種, スレッド) ごとの既定 (def) と RSTNOFJ=1 (rsnf) の状態・秒・ノード数・最初の暫定解の時刻・目的値・再スタート数・FJ を省いた回数
- 1T の既定の記録から、再スタートの後の回で暫定解があるときの FJ の秒 (「start solution from before the restart: accepted true」の行から
  次の行までの間。1T の FJ は根の LP の前に同期で回るのでこの間がほぼ FJ の秒。4T は FJ が別スレッドで並ぶので数えない)
- 両腕とも回した組の時間の比 (rsnf/def、shift 1 の幾何平均)
出力: parse.json・parse.md (python3 parse.py)
"""
import glob, gzip, json, math, os, re

D = os.path.dirname(os.path.abspath(__file__))
T = re.compile(r"^\[\s*([0-9.]+)\] (.*)$")


def fj_gaps(path, mark):
    """再スタートの後の回 (暫定解あり) の FJ の間の並び (1T)。既定の記録では「start solution from before the restart: accepted true」の行
    から次の行まで、RSTNOFJ の記録では RSTNOFJ の行から次の行まで。分けた成分などの入れ子の求解の行を数えないように、その後に
    「SHRINK presolve end: restart k (k >= 1)、incumbent あり」が来た回だけを数える"""
    if not os.path.exists(path):
        return None
    out, mark_t, pend = [], None, None
    with gzip.open(path, "rt", errors="replace") as f:
        for line in f:
            m = T.match(line)
            if not m:
                continue
            t, s = float(m.group(1)), m.group(2)
            if mark_t is not None:
                pend, mark_t = round(t - mark_t, 2), None
            if s.startswith(mark):
                mark_t, pend = t, None
            elif (mm := re.match(r"MIP: SHRINK presolve end: restart (\d+), t \S+, incumbent (\S+)", s)):
                if pend is not None and int(mm.group(1)) >= 1 and mm.group(2) != "none,":
                    out.append(pend)
                pend = None
    return out


def rows():
    r = {}
    for fn in sorted(glob.glob(os.path.join(D, "res_*.jsonl"))):
        for line in open(fn):
            if not line.strip():
                continue
            d = json.loads(line)
            r[(d["problem"], d["seed"], d["threads"], d["arm"])] = d
    return r


def main():
    R = rows()
    keys = sorted({(p, s, t) for (p, s, t, a) in R})
    out = []
    for p, s, t in keys:
        d, n = R.get((p, s, t, "def")), R.get((p, s, t, "rsnf"))
        if d is None:
            continue
        e = dict(problem=p, seed=s, threads=t, host=d["host"], src=d["src"])
        for a, x in (("def", d), ("rsnf", n)):
            if x is None or not isinstance(x["result"], dict) or "time" not in x["result"]:
                e[a] = None if x is None else dict(status=x["result"].get("status") if isinstance(x["result"], dict) else x["result"])
                continue
            r = x["result"]
            e[a] = dict(status=r["status"], time=r["time"], nodes=r["nodes"], obj=r.get("objective"), bound=r.get("bound"),
                        first=r.get("first_solution_time"), restarts=x["restarts"], fj_skipped=x["fj_skipped"])
        if t == 1:
            g = fj_gaps(os.path.join(D, "logs", f"{p}_s{s}_t{t}_def.log.gz"), "MIP: start solution from before the restart: accepted true")
            e["def_fj_gaps"] = g
            # 1T の既定の記録でも、ふつう 1 つ目の後の間は FJ だが、暫定解を持って入った回の数 (= rsnf が省く数の目安) だけ数える
            e["rsnf_gaps"] = fj_gaps(os.path.join(D, "logs", f"{p}_s{s}_t{t}_rsnf.log.gz"), "MIP: RSTNOFJ:")
        out.append(e)
    json.dump(out, open(os.path.join(D, "parse.json"), "w"), indent=1)

    def gm(v):
        return math.exp(sum(math.log(x) for x in v) / len(v)) if v else float("nan")

    L = ["# RSTNOFJ の確かめの集計 (parse.py で作る)", ""]
    L.append("| 問題 | 種 | T | 台 | 既定 状態 | 秒 | ノード | 初解 | 再 | RSTNOFJ 状態 | 秒 | ノード | 初解 | 省 | 既定の FJ の秒 (1T) |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    sm = {}
    for e in out:
        d, n = e["def"], e["rsnf"]
        def f(x, k, fmt="{:.1f}"):
            v = x.get(k) if x else None
            return "-" if v is None else (fmt.format(v) if isinstance(v, float) else str(v))
        st = lambda x: "-" if x is None else {"optimal": "opt", "time_limit": "TL"}.get(x.get("status"), str(x.get("status")))
        g = e.get("def_fj_gaps")
        L.append(f"| {e['problem']} | {e['seed']} | {e['threads']} | {e['host']} | {st(d)} | {f(d,'time')} | {f(d,'nodes')} | {f(d,'first')} | {f(d,'restarts')} | "
                 f"{st(n)} | {f(n,'time')} | {f(n,'nodes')} | {f(n,'first')} | {f(n,'fj_skipped')} | {'' if not g else ' '.join(map(str, g))} |")
        if d and n and d.get("time") is not None and n.get("time") is not None:
            k = e["threads"]
            sm.setdefault(k, []).append(e)
    L += ["", "## 両腕とも回した組 (skip_norestart を除く)", ""]
    L.append("| T | 組 | 比 rsnf/def (shift 1 の幾何平均) | FJ を省いた組 | その組の比 | 速い/遅い (5% 超) | 解けた数 def/rsnf | 両方 TL で暫定解が良い/悪い (rsnf) |")
    L.append("|---|---|---|---|---|---|---|---|")
    summ = {}
    for k in sorted(sm):
        v = sm[k]
        rat = [(e["rsnf"]["time"] + 1) / (e["def"]["time"] + 1) for e in v]
        sk = [e for e in v if e["rsnf"]["fj_skipped"] > 0]
        rs = [(e["rsnf"]["time"] + 1) / (e["def"]["time"] + 1) for e in sk]
        fast = sum(1 for x in rat if x < 0.95)
        slow = sum(1 for x in rat if x > 1.05)
        sd = sum(1 for e in v if e["def"]["status"] == "optimal")
        sr = sum(1 for e in v if e["rsnf"]["status"] == "optimal")
        better = worse = 0
        for e in v:
            if e["def"]["status"] == e["rsnf"]["status"] == "time_limit" and e["def"]["obj"] is not None and e["rsnf"]["obj"] is not None:
                a, b = e["def"]["obj"], e["rsnf"]["obj"]
                if abs(a - b) > 1e-6 * max(1, abs(a)):
                    better += b < a
                    worse += b > a
        summ[k] = dict(n=len(v), gm=gm(rat), n_skip=len(sk), gm_skip=gm(rs), fast=fast, slow=slow, solved=(sd, sr), tl_obj=(better, worse))
        L.append(f"| {k} | {len(v)} | {gm(rat):.3f} | {len(sk)} | {gm(rs):.3f} | {fast}/{slow} | {sd}/{sr} | {better}/{worse} |")
    # 1T の FJ の秒: 既定の記録で暫定解を持って入った再スタートの回の FJ の間
    g1 = [x for e in out if e["threads"] == 1 and e.get("def_fj_gaps") for x in e["def_fj_gaps"]]
    g2 = [x for e in out if e["threads"] == 1 and e.get("rsnf_gaps") for x in e["rsnf_gaps"]]
    L += ["", f"1T の既定の記録で、暫定解を持って入った再スタートの回: {len(g1)} 回、その後の間 (ほぼ FJ) の計 {sum(g1):.1f} 秒、最大 {max(g1) if g1 else 0:.2f} 秒。",
          f"1T の RSTNOFJ の記録で、FJ を省いた行の後の間: {len(g2)} 回、計 {sum(g2):.1f} 秒。"]
    # 道の同じさ: 1T で rsnf が FJ を省かなかった組 (再スタートはしたが暫定解なし、または SAME) はノード数が同じはず (時間の上限に当たると違いうる)
    same = [e for e in out if e["threads"] == 1 and e["rsnf"] and e["rsnf"].get("fj_skipped") == 0 and e["def"] and e["def"].get("nodes") is not None]
    eq = [e for e in same if e["def"]["nodes"] == e["rsnf"]["nodes"]]
    L += ["", f"1T で RSTNOFJ が FJ を省かなかった組 {len(same)} 組のうちノード数が同じ組 {len(eq)} 組。違う組: " +
          ", ".join(f"{e['problem']} 種 {e['seed']} ({e['def']['status']} {e['def']['nodes']} / {e['rsnf']['status']} {e['rsnf']['nodes']})" for e in same if e not in eq)]
    open(os.path.join(D, "parse.md"), "w").write("\n".join(L) + "\n")
    json.dump(summ, open(os.path.join(D, "parse_summary.json"), "w"), indent=1)
    print("\n".join(L[-(len(summ) + 8):]))


main()
