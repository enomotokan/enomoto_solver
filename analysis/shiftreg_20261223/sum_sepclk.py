#!/usr/bin/env python3
"""SEPCLK の比べ (P58・4T・300 秒、既定 / FACEEFF2=ab / ab+SEPCLK=pct) を集計する。

使い方: python3 sum_sepclk.py res_a.jsonl [res_b.jsonl ...]
  札は sepclk_def (基準)、sepclk_ab、sepclk_ab1。種違いは問題ごとに平均してから比を出す。
  比べ方は sum_noise.py と同じ ((秒+10) の比の幾何平均、問題を引き直すブートストラップ 2 万回)。
  log (analysis/dynparam_20261223/logs/<札>_<問題>_s<種>_t4_ours.log.gz) から、
  FACEEFF の判定、根のカットの時間の上限の打ち切り ("-> stop")、カットの選び方の試しの終わり方を数える。
"""
import collections, gzip, json, math, os, random, re, sys

A = "sepclk_def"
BS = ["sepclk_ab", "sepclk_ab1"]
NOISY = {"mc11", "timtab1", "noswot"}
LOGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dynparam_20261223", "logs")


def load(paths):
    d = {}
    for path in paths:
        for line in open(path):
            r = json.loads(line)
            d.setdefault((r["problem"], r["seed"]), {})[r["tag"]] = r
    return d


def same_path(a, b):
    ra, rb = a["result"], b["result"]
    if ra["status"] != rb["status"] or ra.get("nodes") != rb.get("nodes"):
        return False
    oa, ob = ra.get("objective"), rb.get("objective")
    if oa is None or ob is None:
        return oa == ob
    return abs(oa - ob) <= 1e-9 * max(1.0, abs(oa))


def ci(vals, reps=20000):
    n = len(vals)
    random.seed(0)
    bs = sorted(sum(random.choice(vals) for _ in range(n)) / n for _ in range(reps))
    return math.exp(sum(vals) / n), math.exp(bs[int(0.025 * reps)]), math.exp(bs[int(0.975 * reps)])


def logscan(tag, p, s):
    f = os.path.join(LOGS, f"{tag}_{p}_s{s}_t4_ours.log.gz")
    out = {"fe": [], "stop": 0, "probe": [], "p2": 0}
    if not os.path.exists(f):
        return None
    for ln in gzip.open(f, "rt", errors="replace"):
        if "FACEEFF:" in ln:
            m = re.search(r"cut round (\d+): FACEEFF: chosen from the face vertices (\d+) .*others (\d+) .*-> (.*)$", ln)
            if m:
                out["fe"].append((int(m[1]), int(m[2]), int(m[3]), "off" if "off" in m[4] else "keep"))
        elif "root cut time cap check" in ln and "-> stop" in ln:
            out["stop"] += 1
        elif "phase 2 time cap reached" in ln:
            out["p2"] += 1
        elif "cut selection probe: compared at" in ln:
            m = re.search(r"compared at (\d+) rounds \(([^)]*)\)", ln)
            out["probe"].append((int(m[1]), m[2]))
        elif "cut selection probe: tie at" in ln:
            out["probe"].append((-1, "tie"))
    return out


def main(paths):
    d = load(paths)
    for B in BS:
        per, solved, mism, moves, nsame = {}, {A: 0, B: 0}, [], [], 0
        for (p, s), v in sorted(d.items()):
            if A not in v or B not in v:
                continue
            a, b = v[A], v[B]
            tl = a["tl"]
            ta, tb = min(a["result"]["time"], tl), min(b["result"]["time"], tl)
            for t, r in ((A, a), (B, b)):
                solved[t] += r["result"]["status"] == "optimal"
            if a["result"]["status"] == "optimal" == b["result"]["status"]:
                oa, ob = a["result"]["objective"], b["result"]["objective"]
                if abs(oa - ob) > 1e-6 * max(1.0, abs(oa)):
                    mism.append((p, s, oa, ob))
            x = math.log((tb + 10) / (ta + 10))
            sp = same_path(a, b)
            nsame += sp
            per.setdefault(p, []).append((x, 0.0 if sp else x))
            moves.append((x, p, s, a["result"]["status"], ta, b["result"]["status"], tb))
        if not per:
            continue
        lr = {p: sum(x for x, _ in v) / len(v) for p, v in per.items()}
        ls = {p: sum(y for _, y in v) / len(v) for p, v in per.items()}
        print(f"== {B} / {A}: 問題 {len(per)}、組 {sum(len(v) for v in per.values())} (同じ道筋 {nsame})")
        print("比 (秒+10): %.3f [%.3f, %.3f]" % ci(list(lr.values())))
        print("同じ道筋を 1 と数えた比: %.3f [%.3f, %.3f]" % ci(list(ls.values())))
        print("mc11・timtab1・noswot を除いた比: %.3f [%.3f, %.3f]" % ci([x for p, x in lr.items() if p not in NOISY]))
        print(f"解けた数: {A} {solved[A]}、{B} {solved[B]}")
        print("目的値の食い違い:", mism if mism else "なし")
        moves.sort()
        print("大きく動いた問題 (比、既定 状態 秒、案 状態 秒):")
        for x, p, s, sa, ta, sb, tb in moves[:6] + moves[-6:]:
            print(f"  {p:22s} 種 {s} {math.exp(x):.2f}  {sa} {ta:.1f}  {sb} {tb:.1f}")
    # log の数え
    tags = [A] + BS
    tot = {t: collections.Counter() for t in tags}
    fe_rows, probe_diff = [], []
    for (p, s), v in sorted(d.items()):
        sc = {t: logscan(t, p, s) for t in tags if t in v}
        for t, o in sc.items():
            if o is None:
                continue
            tot[t]["上限で打ち切り"] += o["stop"]
            tot[t]["phase 2 の上限"] += o["p2"]
            for m, e in o["probe"]:
                tot[t]["試し " + e] += 1
            tot[t]["FACEEFF 判定"] += len(o["fe"])
            tot[t]["FACEEFF off"] += sum(1 for f in o["fe"] if f[3] == "off")
        if any(o and o["fe"] for o in sc.values()):
            fe_rows.append((p, s, {t: (o["fe"] if o else None) for t, o in sc.items()}))
        pr = {t: tuple(o["probe"]) for t, o in sc.items() if o}
        if len(set(pr.values())) > 1:
            probe_diff.append((p, s, pr))
    print("== log の数え (札ごとの合計)")
    keys = sorted(set().union(*[tot[t].keys() for t in tags]))
    for k in keys:
        print(f"  {k:28s} " + "  ".join(f"{t} {tot[t][k]}" for t in tags))
    print("== FACEEFF の判定が出た問題 (ラウンド, 面 本数, 他 本数, 判定)")
    for p, s, f in fe_rows:
        print(f"  {p} 種 {s}: " + "; ".join(f"{t[7:]} {f[t]}" for t in tags if t in f))
    print("== カットの選び方の試しの終わり方が札で違う問題")
    for p, s, pr in probe_diff:
        print(f"  {p} 種 {s}: " + "; ".join(f"{t[7:]} {pr[t]}" for t in tags if t in pr))


if __name__ == "__main__":
    main(sys.argv[1:])
