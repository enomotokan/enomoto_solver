"""P58 の外の並べ替えの対照 (ow) の問題を選ぶ。結果を見る前に固めた決まり (README_ow.md の 2 節)。使い方 (リポジトリの根で): python3 analysis/frac_20261226/pick_ow.py <数える版のコミット>"""
import collections, hashlib, json, re, subprocess, sys
A = "analysis/"; REV = sys.argv[1]
P58 = {j[0].split("__")[0] for j in json.load(open(A + "frac_20261226/jobs_oq_t1.json"))}
R = {r["problem"]: r["result"] for r in map(json.loads, open(A + "objub_20261226/res_kscan.jsonl"))}
W = {p: x["time"] for p, x in R.items() if x["status"] == "optimal" and 2 <= x["time"] <= 60 and p not in P58}
tok = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]*"); C = collections.Counter()
fs = [f for f in subprocess.run(["git", "ls-tree", "-r", "--name-only", REV, "docs", "analysis"], capture_output=True, text=True, check=True).stdout.split("\n") if f.endswith(".md")]
b = subprocess.run(["git", "cat-file", "--batch"], input="".join(f"{REV}:{f}\n" for f in fs).encode(), capture_output=True, check=True).stdout; i = 0
for f in fs:
    e = b.index(b"\n", i); n = int(b[i:e].split()[-1]); s = {t.rstrip(".") for t in tok.findall(b[e + 1:e + 1 + n].decode(errors="replace"))}; i = e + 2 + n
    C.update(p for p in W if p in s)
# 系列: 名前の始めの英字。neos・ns・supportcase は出どころの札にすぎないので 1 問ずつ別に数える
fam = lambda p: p if re.match(r"(neos|ns|supportcase)[-\d]", p) else (re.match(r"[A-Za-z]+", p) or re.match(".*", p)).group(0)
KIN = {fam(p) for p in P58} | {"h"}  # h50x2450 は h80x6320d の仲間
key = lambda p: hashlib.sha256(p.encode()).hexdigest()
def take(c, n):
    k = collections.Counter(); o = []
    for p in sorted(c, key=key):
        if k[fam(p)] < 2 and len(o) < n: k[fam(p)] += 1; o.append(p)
    return o
a = [p for p in W if C[p] <= 10 and fam(p) not in KIN]; d = [p for p in W if C[p] >= 20 and fam(p) not in KIN]
sel = {"A": take(a, 50), "B": take(d, 15)}
json.dump({"rev": REV, **sel, "count": {p: C[p] for g in sel.values() for p in g}, "rec_time": {p: round(W[p], 2) for g in sel.values() for p in g}}, open(A + "frac_20261226/ow_problems.json", "w"), indent=0)
print("母集団", len(W), "A の候補", len(a), "B の候補", len(d), "P58 の仲間で外した", sorted(p for p in W if fam(p) in KIN)); print({k: (len(v), v) for k, v in sel.items()})
