"""count.py の出力をまとめる: python3 sum.py start.jsonl [start|end]。当たった問題 (まとまる行・破れるカットがあるもの) だけを出す"""
import json, sys
at = sys.argv[2] if len(sys.argv) > 2 else "start"
R = [json.loads(l) for l in open(sys.argv[1])]
ok = [(r["p"], v) for r in R for v in r["v"] if v["at"] == at] if R else []
print("問題", len(R), "数えた", len(ok), "数えられず", [(r["p"], r["rc"]) for r in R if not any(v["at"] == at for v in r.get("v", []))])
two = [v for _, v in ok if v["bi"] + v["bc"]]
print("0-1 と 0-1 でない列の 2 列の行がある", len(two), "/ プロービングの含意 (相手が 0-1 でない)", sum(v["prob"] > 0 for _, v in ok), "/ 学んだ節の含意", sum(v["learned"] > 0 for _, v in ok))
last = lambda a: a[-1][2] if a and a[-1][2] is not None else (a[-2][2] if len(a) > 1 else None)
f = lambda v: "-" if v is None else f"{v:.7g}"
print("| 問題 | m | 01-01 | 01-整 | 01-連 | まとめ | 消える | 最大 | 足した文字 | LP | agg | ext | c:p | c:r | c:rp | c:rpl |")
print("|" + "---|" * 16)
for p, v in ok:
    c = {k: last(v["c_" + k]) for k in ("p1", "p", "r", "rp", "rpl")}
    if v["cl"] or v["c_r"] or c["rp"] != c["p"] or c["rpl"] != c["rp"] or (v.get("ext") and v["ext"][1]):
        g = lambda k: f(v[k][2]) + f" ({v[k][0]}本)" if k in v else "-"
        n = lambda k: f(c[k]) + (f" ({v['c_' + k][0][0]})" if v["c_" + k] else "")
        print("|", " | ".join(map(str, [p, v["m"], v["bb"], v["bi"], v["bc"], v["cl"], v["gone"], v["maxcl"], v["grown"], f(v["obj"]), g("agg"), g("ext"), n("p"), n("r"), n("rp"), n("rpl")])), "|")
