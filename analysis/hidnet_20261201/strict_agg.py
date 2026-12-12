"""strict.jsonl (条件を正しくした数え直し、9 節) の集計: python analysis/hidnet_20261201/strict_agg.py"""
import collections, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parents[0] / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
R = [json.loads(l) for l in open(D / "strict.jsonl")]
PAT = (r"rows (\d+) cols (\d+) \| mcf fail '([^']*)' nets (\d+) \| hid nets (\d+) nodes (\d+) capped_arcs (\d+) \| dem nets (\d+) dem_cap (\d+) "
       r"local (\d+) local_nodes (\d+) local_largest (\d+) \| time mcf ([\d.]+) hid ([\d.]+)")
K = ["m", "n", "fail", "nets", "hid", "nodes", "capped", "dem", "dem_cap", "local", "local_nodes", "local_largest", "t_mcf", "t_hid"]
ok = []
for r in R:
    if r["line"]:
        g = re.search(PAT, r["line"]).groups()
        x = dict(zip(K, [g[0], g[1], g[2]] + list(g[3:])))
        for k in K:
            if k != "fail":
                x[k] = float(x[k]) if k.startswith("t_") else int(x[k])
        x["problem"] = r["problem"]
        ok.append(x)
bad = [(r["problem"], r["status"]) for r in R if not r["line"]]
print(f"問題 {len(R)}、数えた {len(ok)}、数えられなかった {len(bad)}: {bad}")
for name, xs in [("全体", ok), ("P", [x for x in ok if x["problem"] in PROBS])]:
    print(f"== {name} {len(xs)} 問")
    print(f"  今の MCF が網を見つけた {sum(1 for x in xs if x['nets'])}、失敗の理由 {collections.Counter(x['fail'] for x in xs if not x['nets']).most_common()}")
    print(f"  隠れた網 (節点の行・容量の行とも要る側が有限) がある {sum(1 for x in xs if x['hid'])}")
    print(f"  需要のある節点を持つ網がある {sum(1 for x in xs if x['dem'])}、さらに容量の行のつく弧もある {sum(1 for x in xs if x['dem_cap'])}")
    print(f"  需要のある節点に容量のつく弧が接する網がある (1 節点の集約が出うる) {sum(1 for x in xs if x['local'])}")
    print(f"  秒 (隠れた網の数え) 最大 {max(x['t_hid'] for x in xs):.2f}")
print()
print("| 問題 | 行 | 列 | 今の MCF (網 / 失敗) | 隠れた網 / 節点 / 容量のつく弧 | 需要あり / +容量 | 1 節点の集約が出うる網 / 節点 / 最大の網の節点 | P |")
print("|---|---|---|---|---|---|---|---|")
for x in sorted(ok, key=lambda x: (-x["local_nodes"], x["problem"])):
    if not x["local"]:
        continue
    print(f"| {x['problem']} | {x['m']} | {x['n']} | {x['nets']} / {x['fail'] or '-'} | {x['hid']} / {x['nodes']} / {x['capped']} | {x['dem']} / {x['dem_cap']} | {x['local']} / {x['local_nodes']} / {x['local_largest']} | {'P' if x['problem'] in PROBS else ''} |")
