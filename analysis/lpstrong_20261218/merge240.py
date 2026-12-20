"""240 問の分担ファイル (res240_s*.jsonl、台ごとに分けたものを含む) を 1 つにまとめ、分担表 shards240.json と突き合わせる:
python analysis/lpstrong_20261218/merge240.py [出力 (既定 res240_all.jsonl)]
- 除く行: Gw2y の res240_s7.jsonl の sorrell3 def_t1 (対の cr が別の台になったため、Jhri が測り直した)。
- 同じ (問題, 設定, 種) が 2 つのファイルにあれば知らせて止まる。分担表にない行・足りない行も知らせる。"""
import json, sys, glob, collections
from pathlib import Path
D = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res240_all.jsonl"
plan = json.loads((D / "shards240.json").read_text())
want = {}
for k, sh in enumerate(plan["shards"]):
    for it in sh:
        want[(it[0], it[1])] = k
rows, src, bad = {}, {}, 0
for F in sorted(glob.glob(str(D / "res240_s*.jsonl"))):
    name = Path(F).name
    for l in open(F):
        if not l.strip():
            continue
        r = json.loads(l)
        if name == "res240_s7.jsonl" and r["problem"] == "sorrell3" and r["cfg"] == "def_t1":
            continue
        key = (r["problem"], r["cfg"], r["seed"])
        if key in rows:
            print("重なり:", key, src[key], name); bad += 1
        rows[key], src[key] = r, name
have = collections.Counter()
for (p, c, s) in rows:
    if (p, c) not in want:
        print("分担表にない:", p, c, s); bad += 1
    else:
        have[want[(p, c)]] += 1
need = collections.Counter(want.values())
for k in sorted(need):
    print(f"分担 {k}: {have[k]}/{need[k]}")
miss = [pc for pc in want if not any((pc[0], pc[1], s) in rows for s in (1,))]
print("足りない:", len(miss), miss[:10])
print("版:", collections.Counter(r.get("commit") for r in rows.values()))
print("状態:", collections.Counter(r["result"].get("status") for r in rows.values()))
if bad == 0 and not miss:
    with open(OUT, "w") as f:
        for key in sorted(rows):
            f.write(json.dumps(rows[key], ensure_ascii=False) + "\n")
    print("書いた:", OUT, len(rows))
else:
    print("書かない (重なり・不足あり)")
