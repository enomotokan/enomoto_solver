"""python3 sum.py: res.jsonl と logs/ から 1 本 1 行の表 (根の終わり・木の始め・最初の解の時刻と値と出所・600 秒の値・ノード数)。
最初の解の時刻は外側の時計 (前処理を含む)、根の終わりはログの行 (求解の時計) + 木の始めの行の outer − solve。HiGHS の出所は最初の解の行の先頭の文字、根の終わりは最初にノード数が 1 以上になった行。"""
import gzip, json, re
f1 = lambda x, k=".6g": "-" if x is None else format(x, k)
rows = [json.loads(l) for l in open("res.jsonl")]
order = ["germanrr", "cmflsp50-24-8-8", "irish-electricity", "bab2", "neos-2746589-doon", "csched007", "csched008", "rd-rplusc-21", "dws008-01", "app1-2", "ns1952667", "neos859080", "peg-solitaire-a3", "physiciansched3-3", "bab6"]
print("| 腕 | 問題 | 種 | 根の LP (秒) | 根の終わり (秒) | 最初の解 (秒・値・出所) | 600 秒の解 | 下界 | ノード |\n|---|---|---|---|---|---|---|---|---|")
for r in sorted(rows, key=lambda r: (r["tag"], ((order + [r["problem"].split("__")[0]]).index(r["problem"].split("__")[0]), r["problem"]), r["seed"])):
    x = r["result"]; t = r["threads"]
    z = gzip.open(f"logs/{r['tag']}_{r['problem']}_s{r['seed']}{'' if t == 1 else '_t%d' % t}_{r['solver']}.log.gz", "rt", errors="replace").read()
    src = ""; root = None
    if r["solver"] == "ours":
        m = re.search(r"TRSTAT: tree start outer ([\d.]+)", z); root = float(m[1]) if m else None
        if x.get("objective") is not None:
            m = re.search(r"^.*(?:new incumbent|root heuristic [^:]+: (?!none|skipped)|: solution|solution found).*$", z, re.M); src = m[0][:110] if m else "?"
        rl = x.get("root_lp_time")
    else:
        rl = x.get("root_lp_time")
        for l in z.splitlines():
            m = re.match(r"^\s*([A-Za-z])?\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+(\S+)\s+(\S+)\s.*?([\d.]+)s\s*$", l)
            if not m: continue
            if not src and m[7] != "inf": src = f"{m[1]}"; x["first_solution_time"] = float(m[8]); x["first_solution_objective"] = float(m[7])
            if root is None and int(m[2]) >= 1: root = float(m[8])
    if x.get("objective") in (float("inf"), float("-inf")): x["objective"] = None
    fs = f"{f1(x.get('first_solution_time'), '.0f')}・{f1(x.get('first_solution_objective'), '.8g')}・{src}" if x.get("objective") is not None else "なし"
    print(f"| {r['tag']} | {r['problem']} | {r['seed']} | {f1(rl, '.1f')} | {f1(root, '.0f')} | {fs} | {f1(x.get('objective'), '.8g')} | {f1(x.get('bound'), '.8g')} | {x.get('nodes')} |")
