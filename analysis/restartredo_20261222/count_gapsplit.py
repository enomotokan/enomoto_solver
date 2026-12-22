"""gapsplit (analysis/gapsplit_20261221) の当方のログ 100 問で、再スタートの回数を数える。
根の再スタートと木の再スタートは「restart N: pseudocost observations ... nodes X」の X (0 なら根) で分ける。
gapsplit のログは KEEP の行だけで時刻がないので、ここでは回数と、各回の「newly fixed」と SHRINK の秒だけを出す。"""
import gzip, json, re, sys
from pathlib import Path
G = Path(__file__).resolve().parent.parent / "gapsplit_20261221"
probs = json.load(open(G / "problems.json"))
summ = json.load(open(G / "summ.json"))
cause = {}
for r in (summ if isinstance(summ, list) else summ.get("rows", [])):
    if isinstance(r, dict) and "problem" in r:
        cause[r["problem"]] = r.get("cause") or r.get("main") or ""
out = []
for p in probs:
    name = p["problem"]
    f = G / "logs" / f"{name}_ours.log.gz"
    if not f.exists():
        continue
    L = gzip.open(f, "rt", errors="replace").read().splitlines()
    # 「restart N: pseudocost observations ... nodes X」の X が 0 なら根の再スタート、正なら木の再スタート
    nodes = [int(m.group(1)) for l in L for m in [re.match(r"MIP: restart \d+: pseudocost observations.*nodes (\d+)", l)] if m]
    root = [x for x in nodes if x == 0]
    tree = [x for x in nodes if x > 0]
    nr = max([int(m.group(1)) for l in L for m in [re.search(r"SHRINK presolve end: restart (\d+)", l)] if m] or [0])
    fh = G / "logs" / f"{name}_highs.log.gz"
    hs = sum(1 for l in gzip.open(fh, "rt", errors="replace") if "restarting" in l) if fh.exists() else None
    out.append(dict(problem=name, group=p["group"], root=len(root), tree=len(tree), shrink_max=nr, highs=hs))
json.dump(out, open(Path(__file__).with_name("count_gapsplit.json"), "w"), ensure_ascii=False, indent=0)
n = len(out)
print("問題", n)
for g in sorted(set(o["group"] for o in out)):
    s = [o for o in out if o["group"] == g]
    print(g, len(s), "再スタートあり", sum(1 for o in s if o["shrink_max"] > 0), "根", sum(1 for o in s if o["root"]), "木", sum(1 for o in s if o["tree"]))
print("計 再スタートあり", sum(1 for o in out if o["shrink_max"] > 0), "根", sum(1 for o in out if o["root"]), "木", sum(1 for o in out if o["tree"]))
print("HiGHS 再スタートあり", sum(1 for o in out if o["highs"]), "回の計", sum(o["highs"] or 0 for o in out), "/ 当方 回の計", sum(o["shrink_max"] for o in out))
print("両方", sum(1 for o in out if o["highs"] and o["shrink_max"]), "当方だけ", sum(1 for o in out if not o["highs"] and o["shrink_max"]), "HiGHS だけ", sum(1 for o in out if o["highs"] and not o["shrink_max"]))
for o in out:
    if o["shrink_max"]:
        print(" ", o["problem"], o["group"], "根", o["root"], "木", o["tree"], "回", o["shrink_max"], "HiGHS", o["highs"])
