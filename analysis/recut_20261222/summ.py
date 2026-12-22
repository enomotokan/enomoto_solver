"""recut 段 1 のまとめ: python3 summ.py res_s1_*.jsonl
問題・種・時点ごとに、固定・締めの数、木の下界、刈りの上限、各腕の根の界 (と書き出しの求解の根の界 (a))、深いノードの LP の値
(打ち切り値以上は閉じたとみなす) を b と比べて、閉じた数・上がった数・上がり幅 (中央値、刈りの上限と木の下界の差に対する割合) を出す。"""
import json, sys, statistics as st
rows = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
dumps = {(r["problem"], r["seed"]): r for r in rows if r["arm"] == "dump"}
ev = {}
for r in rows:
    if r["arm"] != "dump": ev.setdefault((r["problem"], r["seed"], r["t"]), {})[r["arm"]] = r
cs = {}
for (p, s, t), a in ev.items():
    for k in ("c", "c500"):
        if k in a: cs[(p, s, k)] = a[k]
for (p, s, t), a in sorted(ev.items()):
    i = next(iter(a.values()))["info"]
    d = dumps.get((p, s)); ra = ((d or {}).get("result") or {}).get("root_bound")
    lb, co = i["tree_lb"], i["cutoff"]
    gap = (co - lb) if co is not None and lb is not None else None
    print(f"\n{p} s{s} t{t}: 固定 int {i['fixed_int']} cont {i['fixed_cont']} 締め int {i['tight_int']} cont {i['tight_cont']} (元の固定 {i['fixed0']}, n {i['n']}) "
          f"再スタート {i['restarts']} プール {i['pool']} 木の下界 {lb:.8g} 刈りの上限 {co if co is None else f'{co:.8g}'} (a) 根 {ra}")
    base = a.get("b")
    for k in ("b", "c", "c500", "d", "d500", "dp", "e"):
        r = a.get(k) or (cs.get((p, s, k)) if k in ("c", "c500") else None)
        if not r: continue
        line = f"  {k:5s} 根 {r['root']} ({r['root_t']}s 全 {r['wall']}s) "
        if r["root"] is not None and gap: line += f"[木の下界との差 {(r['root'] - lb) / gap:+.3f} gap] "
        if r["status"] and r["root"] is None: line += f"状態 {r['status']} 目的 {r['objective']} "
        nd = r["nodes"]
        same_t = r.get("t") == t  # c・c500 は時点によらず 1 回だけ解くので、ほかの時点のノードとは比べない
        if nd and base and base["nodes"] and len(nd) == len(base["nodes"]) and k != "b" and same_t:
            bn = base["nodes"]
            cl = lambda x: x == float("inf") or (co is not None and x >= co)
            closed = sum(cl(x) for x in nd); closed_b = sum(cl(x) for x in bn)
            up = [(x - y) / gap for x, y in zip(nd, bn) if not cl(x) and not cl(y) and gap]
            line += f"ノード 閉 {closed} (b {closed_b}) 上 {sum(u > 1e-9 for u in up)} 下 {sum(u < -1e-9 for u in up)} 中央 {st.median(up) if up else 0:+.4f} gap"
        elif not same_t:
            line += f"(ノードは t{r.get('t')} のもの)"
        elif nd and k == "b":
            cl = lambda x: x == float("inf") or (co is not None and x >= co)
            line += f"ノード 閉 {sum(cl(x) for x in nd)} / {len(nd)}"
        print(line)
