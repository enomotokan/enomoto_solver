"""A (ENOMOTO_MIP_DEPDROP=sa: 従属な等式を落とすのを対称性の検出の後にする) + B (ENOMOTO_MIP_SYM_OF_ORBIT_AUTO=1: orbital fixing の
Schreier の軌道の上限を問題の大きさと記憶の予算から決める) と既定の比べの分担表: python analysis/slow_coll_20261219/symfix/plan.py [shards.json]
→ 回すのは analysis/lcgbank1t_20261210/run.py K 分担表 結果。
- 腕: ab (A+B)、def (今の既定)。同じ (問題, スレッド数) の腕は続けて解き、腕の順は問題ごとに入れ替える。種 1。
- 分担 0: 対称性の問題のうち A で群が変わるもの (screen.jsonl で既定と A の生成元・軌道が違うもの、31 問) の 1T・4T、300 秒。
- 分担 1: 対称性の問題のうち B だけが効きうるもの (軌道が 256 を超えうる、群は既定と同じ) から 16 問、4T、300 秒。
- 分担 2: P58 1T 600 秒、分担 3: P58 4T 600 秒。"""
import json, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
R = {}
for l in (D / "screen.jsonl").read_text().splitlines():
    d = json.loads(l); R.setdefault(d["problem"], {})[d["cfg"]] = d


def grp(s):
    if not s: return None
    m = re.search(r"symmetry: (\d+) generators, (\d+) orbits on (\d+) columns", s[-1])
    return tuple(map(int, m.groups())) if m else (0, 0, 0)


ALIST = [p for p, c in R.items() if "def" in c and "A" in c and grp(c["def"]["sym"]) != grp(c["A"]["sym"])]
BLIST = ["cvs08r139-94", "pigeon-10", "pigeon-13", "neos-3083784-nive", "neos-5182409-nasivi", "neos-503737", "neos-555884",
         "neos-826650", "supportcase18", "neos-1337307", "wachplan", "cod105", "queens-30", "neos-3654993-kolva", "neos-1171737", "neos22"]
ARM = {"ab": {"ENOMOTO_MIP_DEPDROP": "sa", "ENOMOTO_MIP_SYM_OF_ORBIT_AUTO": "1"}, "def": {}}
CFGS = {f"{a}_{t}": v for a, v in ARM.items() for t in ("t1", "t4")}
arms = list(ARM)


def rows(probs, ts, lim, st):
    out = []
    for t in ts:
        for i, p in enumerate(probs):
            for a in (arms if i % 2 == 0 else arms[::-1]):
                out.append([p, f"{a}_{t}", 1, lim, st])
    return out


shs = [rows(ALIST, ("t1", "t4"), 300, "symA"), rows(BLIST, ("t4",), 300, "symB"),
       rows(P58, ("t1",), 600, "p58"), rows(P58, ("t4",), 600, "p58")]
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, [len(s) for s in shs], ALIST)
