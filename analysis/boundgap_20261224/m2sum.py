"""段 2 (4T) の読み取り: 腕ごとに、根のカットのループの区間・止まった理由・最初の木の行の時刻・解と下界。使い方: python3 m2sum.py <結果.jsonl> ..."""
import gzip, json, re, sys
for f in sys.argv[1:]:
    print("##", f)
    print("tag problem seed | loops [start-end rounds reason lp0->lp1] | 木の始まりの秒 (r=再始動の回数) | nodes obj bound first_sol")
    for l in open(f):
        d = json.loads(l); r = d["result"]
        p = f"logs/{d['tag']}_{d['problem']}_ours_s{d['seed']}.log.gz"
        ts, loops, cur, tree, stop, last = None, [], None, None, "", 0.0
        for x in gzip.open(p, "rt", errors="replace"):
            m = re.search(r'^CUTSTOP .*?"reason":"(\w+)","restarts":(\d+),"bg":(\w+),"second":(\w+),"rounds":(\d+)', x)
            if m: stop = (m[1], m[2], m[3], m[4], m[5]); continue
            m = re.match(r"TRSTAT: tree start outer (\S+) solve (\S+) restarts (\d+)", x)
            if m: tree = (tree or "") + f" {m[1]}(r{m[3]})"
            if not x.startswith("MIP:"): continue
            m = re.search(r"cut round (\d+): \d+ cuts .*obj (\S+) \((\S+)s\)", x)
            if m:
                t = float(m[3])
                if m[1] == "0" or cur is None: cur = [last, t]
                cur[1] = t
            m = re.search(r"cut loop done: .*obj (\S+) -> (\S+)", x)
            if m and cur: loops.append(f"[{cur[0]:.0f}-{cur[1]:.0f} {'/'.join(stop)} {m[1]}->{m[2]}]"); cur = None
            m = re.search(r"\((\d+\.\d+)s\)", x)
            if m: last = max(last, float(m[1]))
        print(d["tag"], d["problem"], d["seed"], "|", *loops[:5], "+%d" % max(0, len(loops) - 5), "|", tree, "|", r["nodes"], r["objective"], r["bound"], r["first_solution_time"])
