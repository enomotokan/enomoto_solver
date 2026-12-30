"""根で足したカットが元の行・前のカットを支配する数の表 (13 節): python domtab.py 記録の置き場 (ENOMOTO_MIP_DEBUG_CUTDOM=1 の標準エラー、問題ごとに 1 つ)"""
import collections, glob, os, re, sys
T = collections.defaultdict(lambda: [0] * 14); np = 0; skip = 0; top = []
for f in sorted(glob.glob(sys.argv[1] + "/*.log")):
    # かけ直しのたびに m0 が変わっても、数えは求解を通した累計なので最後の行だけ見る
    L = [l for l in open(f) if l.startswith("CUTDOM")]
    if not L: print("記録なし", os.path.basename(f), open(f).read()[-80:].strip()); continue
    np += 1; skip += int(re.search(r"skip (\d+)", L[-1])[1]); s = [0] * 14
    for g in L[-1].split(" | ")[1:]:
        k, v = g.split()[0], [int(x) for x in re.findall(r"-?\d+", " ".join(g.split()[1:]))]
        for a in (T[k], T["計"], s):
            for i, x in enumerate(v): a[i] += x
            a[13] += 0
    top.append((s[1] + s[6], s[2] + s[7], s[0], os.path.basename(f)[:-4]))
print(f"記録のある問題 {np}、手間の上限で比べ残したカット {skip}")
print("| 族 | カット | 同じ列: 元の行を支配 | 同じ列: 前のカットを支配 | 違う列: 元の行を支配 | 違う列: 前のカットを支配 | 支配された元の行 (うち 2 項・締まっていた) | 前のカットと同じ |\n|---|---|---|---|---|---|---|---|")
for k, v in sorted(T.items(), key=lambda t: -t[1][0]): print(f"| {k} | {v[0]} | {v[1]} | {v[2]} | {v[6]} | {v[7]} | {v[3] + v[8]} ({v[11]}・{v[12]}) | {v[5] + v[10]} |")
print("元の行の支配の多い順 (元の行、前のカット、カット):", " / ".join(f"{p} {a}・{b}・{c}" for a, b, c, p in sorted(top, reverse=True)[:10]))
print("前のカットの支配の多い順:", " / ".join(f"{p} {b}・{c}" for a, b, c, p in sorted(top, key=lambda t: -t[1])[:8]))
