"""影の溜め (ENOMOTO_MIP_PROOFSHADOW) の数えの表。python3 shadow_summ.py <札> <logs のディレクトリ>
大きさは今の上限の 1/4・1/2・1・2・4 倍。
- 刈り: その大きさの溜めが刈るノードの数。増減: 今の大きさが刈らずその大きさだけが刈る / 今の大きさだけが刈る。
- 手間: 差分の更新の項の数の、今の大きさとの比。証明の秒は NODEPROF の p_refresh + p_delta + p_scan (影の分 p_shadow は除く)。
- 正味: (増えた刈り − 減った刈り) × 証明と影を除いた 1 ノードの秒 − (手間の比 − 1) × 証明の秒。木の秒 (影を除く) に対する %。
  減った側は、刈れなかったノードの下の木の分を数えないので、小さくする側の正味は多めの見積もり。"""
import glob, gzip, json, re, sys
tag, logs = sys.argv[1], sys.argv[2]
M = ["1/4", "1/2", "1", "2", "4"]
print("| 問題 | 上限 | 評価 | 足した | 捨てた (本数/非零) | 未使用のまま捨てた | 刈り 1/4・1/2・1・2・4 | 増 2・4 倍 | 減 1/4・1/2 | 手間の比 1/4・1/2・2・4 | 証明の秒/木の秒 | 正味 % 1/4・1/2・2・4 | 影と本物の一致 |")
print("|" + "---|" * 13)
for f in sorted(glob.glob(f"{logs}/{tag}_*_s*_ours.log.gz")):
    txt = gzip.open(f, "rt").read()
    R = [json.loads(l[12:]) for l in txt.splitlines() if l.startswith("PROOFSHADOW {")]
    name = re.search(rf"{tag}_(.*)_ours", f).group(1)
    if not R:
        print(f"| {name} | 証明なし |" + " |" * 11); continue
    s = {}
    for r in R:
        for k, v in r.items():
            if isinstance(v, list) and v and isinstance(v[0], list): v = sum(v, [])
            s[k] = v if k in ("n", "cap") else ([a + b for a, b in zip(s[k], v)] if isinstance(v, list) else s[k] + v) if k in s else v
    sec = {m[0]: float(m[1]) / 1e3 for m in re.findall(r"NODEPROF time (\S+)\s+([\d.]+) ms", txt)}
    pf = sum(sec.get(k, 0) for k in ("p_refresh", "p_delta", "p_scan")); sh = sec.get("p_shadow", 0)
    tree = sum(sec.values()) - sh
    per = (tree - pf) / max(s["calls"], 1)
    wr = [w / max(s["work"][2], 1) for w in s["work"]]
    net = [100 * ((s["gain"][i] - s["loss"][i]) * per - (wr[i] - 1) * pf) / max(tree, 1e-9) for i in range(len(wr))]
    a = s["agree"]
    pct = lambda x: f"{100 * x / max(s['calls'], 1):.1f}"
    print(f"| {name} | {s['cap']} | {s['calls']} | {s['adds']} | {s['evict_cap'][2]}/{s['evict_nnz'][2]} | {s['evict_unused']} | " + "・".join(pct(x) + "%" for x in s["pruned"][:5]) +
          f" | {pct(s['gain'][3])}%・{pct(s['gain'][4])}% | {pct(s['loss'][0])}%・{pct(s['loss'][1])}% | " + "・".join(f"{wr[i]:.2f}" for i in (0, 1, 3, 4)) +
          f" | {pf:.1f}/{tree:.1f} | " + "・".join(f"{net[i]:+.1f}" for i in (0, 1, 3, 4)) + f" | {100 * (a[0] + a[3]) / max(sum(a), 1):.2f}% |")
    if len(sys.argv) > 3: print("  間隔 (刈り)", s["age_prune"], "(締め)", s["age_tight"], "締めたノード 多/少", s["tmore"], s["tless"])
    if len(sys.argv) > 3 and len(s["pruned"]) > 5:
        for i, nm in ((1, "半分"), (2, "今"), (5, "貸し借り 1 倍"), (6, "貸し借り 4 倍"), (7, "貸し借り 1 倍・刈りだけ")):
            print(f"  規則 {nm}: 刈り {pct(s['pruned'][i])}% (増 {pct(s['gain'][i])} 減 {pct(s['loss'][i])}) 締めた本数の比 {s['tight'][i] / max(s['tight'][2], 1):.2f} 平均の本数 {s['live'][i] / max(s['calls'], 1):.0f} 手間の比 {wr[i]:.2f} 規則で捨てた {s['evict_rule'][i]} 正味 {net[i]:+.1f}%")
        print(f"  作った手間の平均 {s['build_sum'] / max(s['adds'], 1):.3g}")
