"""LCG の内訳の診断 (LWCOUNT の行、8.7 節) のまとめ: python3 lwsum.py <infab.py の結果.jsonl>"""
import json, re, sys
print("| 問題 | 腕 | 決定 | 葉 | LCG 秒: 全体・伝播・目的の行・学んだ行・葉 | 締め: 初めて有限・有限の側・整数 | うち同じ決定で 2 度目以降 | 1 決定の最大 | 説明に選ばれた回数 (同じ順) | 選ばれた ÷ 締め (同じ順) | ほかの伝播が選ばれた回数 (同じ順) |\n|---|---|---:|---:|---|---|---|---:|---|---|---|")
for d in map(json.loads, open(sys.argv[1])):
    m = re.findall(r"^LWCOUNT \[(.*)\]", open(f"{sys.argv[1]}.log/{d['p']}_{d['q']}_{d['seed']}_{d['t']}_{d['arm']}.err").read(), re.M)
    if not m: print("数えなし", d["p"], d["arm"], d["status"]); continue
    a = [int(x) for x in m[-1].split(", ")]; j = lambda v: "・".join(map(str, v))
    print(f"| {d['p']} | {d['arm']} | {a[30]} | {a[31]} | {j('%.1f' % (a[i] / 1e9) for i in (24, 20, 21, 22, 23))} | {j(a[0:3])} | {j(a[3:6])} | {a[6]} | {j(a[10:13])} | {j('—' if not n else '%.3g' % (u / n) for u, n in zip(a[10:13], a[0:3]))} | {j(a[13:16])} |")
