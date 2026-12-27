"""hashhot/*.json の上位 25 行を、ソースの行を見て「手間の数え」(ticks.rs の中の標本) と「ハッシュ」に分け直す (hashhot.py の分類は両方をハッシュと数えていた)。
python3 hashsplit.py [上位の数]。行番号は診断ビルドの作業木 es_lc のもの。CPU 5 秒未満の問題は除く"""
import collections, glob, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path("/home/user/es_lc"); src = {}
def line(f, n):
    if f not in src: src[f] = (WT / f).read_text().splitlines()
    return src[f][n - 1].strip()
A = {"tick": collections.defaultdict(dict), "hash": collections.defaultdict(dict)}; T = collections.defaultdict(dict); n = 0
for g in glob.glob(str(D / "hashhot/*.json")):
    j = json.load(open(g))
    if j["cpu"] < 5: continue
    n += 1
    for k, v in j["at"]:
        m = re.match(r"(\S+?):(\d+)", k); t = line(m[1], int(m[2]))
        c = "tick" if re.search(r"ticks::|tick\.|_WORK|CHG_COUNT|lcg_count", t) else "hash"
        A[c][f"{m[1]}:{m[2]} `{t[:80]}`"][j["problem"]] = v / j["cpu"]; T[c][j["problem"]] = T[c].get(j["problem"], 0) + v / j["cpu"]
for c in A:
    print(f"\n## {c}: {n} 問の平均 {sum(T[c].values())/n:.2%}、多い問題", [(p, f"{v:.1%}") for p, v in sorted(T[c].items(), key=lambda t: -t[1])[:8]])
    for k, d in sorted(A[c].items(), key=lambda t: -sum(t[1].values()))[:int(sys.argv[1]) if len(sys.argv) > 1 else 15]:
        print(f"- {k}: 平均 {sum(d.values())/n:.2%}、1% 以上 {sum(v >= .01 for v in d.values())} 問、最大", *[f"{p} {v:.1%}" for p, v in sorted(d.items(), key=lambda t: -t[1])[:2]])
