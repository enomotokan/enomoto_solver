"""end.jsonl の表: カット後の根の LP の解を切る本数 (1 ラウンド目) と、足し切った後の LP の値"""
import json, sys
f = lambda x: "-" if x is None else f"{x:.7g}"
print("| 問題 | カット前 | カット後 | 行のまとめ agg | ext | プロービング 1 本ずつ | プロービング (まとめ) | 行の含意 (まとめ) | 両方 | + 学んだ節 | 学んだ節の数 |\n|" + "---|" * 11)
for l in open(sys.argv[1]):
    d = json.loads(l); v = {x["at"]: x for x in d["v"]}
    if "end" not in v:
        print(f"| {d['p']} | {f(v['start']['obj']) if 'start' in v else '-'} | 届かず ({d['rc']}) |" + " |" * 8); continue
    e = v["end"]
    a = lambda k: f"{f(e[k][2])} ({e[k][1]}/{e[k][0]})" if e.get(k) else "-"
    c = lambda k: f"{f(e[k][-1][2])} ({e[k][0][0]})" if e.get(k) else "-"
    print("|", " | ".join([d["p"], f(v["start"]["obj"]) if "start" in v else "-", f(e["obj"]), a("agg"), a("ext"), *map(c, ("c_p1", "c_p", "c_r", "c_rp", "c_rpl")), str(e.get("learned"))]), "|")
