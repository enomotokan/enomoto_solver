"""res12.jsonl と logs/*_ncd.log.gz から nodecap.md を作る (このディレクトリで python3 nodecap_tab.py)"""
import gzip, json
S = json.load(open("nodecap_sample.json")); R = {r["p"]: r for r in map(json.loads, open("res12.jsonl"))}
X = {}; bad = []
for p in S["p58"] + S["sample"]:
    L = [l for l in gzip.open(f"logs/{p}_q0_ncd.log.gz", "rt", errors="replace") if l.startswith("NODECAP ")]
    # 解き直しのある走は行が複数出るが、数えも手間も積み上げなので最後の行を使う。秒の分母は走全体の秒 (行の秒は解き直しで 0 に戻る)
    if L: X[p] = json.loads(L[-1][8:]); X[p]["total"][1] = R[p]["time"]
    else: bad.append((p, R[p]["status"], R[p]["nodes"]))
pc = lambda a, b: 100 * a / b if b else 0.0
f = lambda c, k, i: pc(c[k][i], c["total"][i])
o = ["# 木のノードの LP が切られる数 (既定・1T・300 秒・種 1・元の並び)", "", "割合の分母は、手間・秒とも求解全体。「続けて」= 2 回切られた LP が 2 つ以上続いた列の中。切られた LP が 1 つもない問題は表に出さない。", ""]
for name, P in (("P58", S["p58"]), ("1T で解けない 40 問", S["sample"])):
    P = [p for p in P if p in X]; C = [X[p] for p in P]; s = lambda k: sum(c[k] for c in C)
    o += [f"## {name} ({len(P)} 問)", "",
          f"- ノードの LP {s('n')} 回、切られた {s('cut')} 回 ({pc(s('cut'), s('n')):.3f}%)、うち解き直しも切られた {s('cut2')} 回 ({pc(s('cut2'), s('cut')):.1f}%)。",
          f"- 切られた LP がある問題 {sum(c['cut'] > 0 for c in C)}、2 回切られた LP がある {sum(c['cut2'] > 0 for c in C)}、2 つ以上続いた {sum(c['longest'] > 1 for c in C)}、続けて切られる手間が 1 割超 {sum(f(c, 'w_run', 0) > 10 for c in C)} (秒で 1 割超 {sum(f(c, 'w_run', 1) > 10 for c in C)})。", "",
          "| 問題 | 状態 | ノードの LP | 切られた | 解き直しも切られた | 最長の列 | 続けて: 手間% / 秒% | 2 回切られた: 手間% / 秒% | 切られた全部: 手間% / 秒% | LP 全部: 手間% / 秒% |", "|---|---|---|---|---|---|---|---|---|---|"]
    for p in sorted(P, key=lambda p: (-f(X[p], "w_run", 0), -f(X[p], "w_cut", 0))):
        c = X[p]
        if c["cut"]: o.append(f"| {p} | {R[p]['status']} | {c['n']} | {c['cut']} ({pc(c['cut'], c['n']):.1f}%) | {c['cut2']} ({pc(c['cut2'], c['cut']):.0f}%) | {c['longest']} | " + " | ".join(f"{f(c, k, 0):.1f} / {f(c, k, 1):.1f}" for k in ("w_run", "w_cut2", "w_cut", "w_all")) + " |")
    o.append("")
o += [f"NODECAP の行がない問題 (木の求解に入る前に終わった。問題, 状態, ノード): {bad}"]
open("nodecap.md", "w").write("\n".join(o) + "\n"); print("\n".join(o))
print({p: c["err"] for p, c in X.items() if c["err"]}, [(p, X[p]["n"]) for p in S["sample"] if p in X and X[p]["n"] < 5])
