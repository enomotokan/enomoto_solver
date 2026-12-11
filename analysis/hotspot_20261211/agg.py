"""out/<版>_<問題>_<スレッド>t.self.txt をまとめる。
python agg.py 版 スレッド [上位の数] → 問題ごとの上位の関数 (自身の時間) とその合計、問題をまたいだ関数ごとの割合の表 (Markdown)。
名前は dem.py の近似の取り出し。同じ名前に落ちる記号 (閉包・単相化の別の版) は足し合わせる。"""
import glob, json, re, sys
from collections import defaultdict
from dem import name

v, th = sys.argv[1], sys.argv[2]
k = int(sys.argv[3]) if len(sys.argv) > 3 else 20
tabs, res = {}, {}
for f in sorted(glob.glob(f"out/{v}_*_{th}t.self.txt")):
    prob = f[len(f"out/{v}_"):-len(f"_{th}t.self.txt")]
    d = defaultdict(float)
    for l in open(f):
        m = re.match(r"\s*([\d.]+)%\s+(?:[\d.]+%\s+)?\[.\]\s+(\S+)", l)
        if m:
            d[name(m.group(2))] += float(m.group(1))
    tabs[prob] = d
    try:
        res[prob] = json.load(open(f.replace(".self.txt", ".result.json")))
    except Exception:
        res[prob] = {}
for prob, d in tabs.items():
    top = sorted(d.items(), key=lambda x: -x[1])[:k]
    r = res[prob]
    print(f"\n### {prob} ({r.get('status')}, {r.get('time', 0):.1f} 秒, ノード {r.get('nodes')}) 上位 {k} の合計 {sum(x[1] for x in top):.1f}%\n")
    print("| % | 関数 |\n|---|---|")
    for n, p in top:
        print(f"| {p:.1f} | `{n}` |")
allf = defaultdict(dict)
for prob, d in tabs.items():
    for n, p in d.items():
        allf[n][prob] = p
rank = sorted(allf.items(), key=lambda x: -max(x[1].values()))[:40]
probs = list(tabs)
print("\n### 関数 × 問題 (どれかの問題で上位のもの、自身の時間 %)\n")
print("| 関数 | " + " | ".join(probs) + " |\n|---|" + "---|" * len(probs))
for n, ps in rank:
    print(f"| `{n}` | " + " | ".join(f"{ps[p]:.1f}" if p in ps else "" for p in probs) + " |")
