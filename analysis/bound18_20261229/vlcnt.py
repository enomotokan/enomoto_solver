"""手 A が実際に当たる数と、P58 で道筋が変わらないこと: python3 vlcnt.py run 出力.jsonl | sum 出力.jsonl (時間の比べには使わない。並列 4)
run: 256 本を `sqld` (上限 5 秒) と `eqld` (上限 20 秒) で走らせてログの VALLINK の行を数える。P58 は元・`sq`・`eq` を上限 60 秒・1T で走らせ、答えとノード数を比べる"""
import json, os, re, subprocess, sys
D = os.path.dirname(os.path.abspath(__file__)); L = os.environ["B18_LOG"]; out = sys.argv[2]
ALL = [json.loads(l)["p"] for l in open(D + "/codeeq.jsonl")]; P58 = json.load(open(D + "/../lcggain_20261208/p58.json"))
if sys.argv[1] == "run":
    for v, tl in (("sqld", 5), ("eqld", 20)): subprocess.run([sys.executable, D + "/run.py", out, "4", str(tl), "1"] + [f"{p}-c_{v}|{p}|ours|1|ENOMOTO_MIP_VALLINK={v}" for p in ALL], stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, D + "/run.py", out, "4", "60", "1"] + [f"{p}-p_{v or 'org'}|{p}|ours|1|" + (f"ENOMOTO_MIP_VALLINK={v}" if v else "") for p in P58 for v in ("", "sq", "eq")], stdout=subprocess.DEVNULL)
else:
    pat = re.compile(r"VALLINK \w: linked by value (\d+) equations \((\d+) .*?, (\d+) inequalities, (\d+) equations of 3")
    def hit(name):
        r = [0, 0, 0]
        for l in open(f"{L}/{name}_ours_t1_s1.log"):
            m = pat.search(l)
            if m: r = [max(a, int(m[k])) for a, k in zip(r, (1, 3, 4))]
        return r
    H = {v: {p: hit(f"{p}-c_{v}") for p in ALL} for v in ("sqld", "eqld")}
    for k, nm in enumerate(("等式 2 組", "不等式", "3 組以上")):
        a, b = ({p for p in ALL if H[v][p][k]} for v in ("sqld", "eqld")); print(nm, "s", len(a), "e", len(b), "s だけ", sorted(a - b), "e だけ", sorted(b - a)); print("   両方", [(p, H["sqld"][p][k], H["eqld"][p][k]) for p in sorted(a & b)], "P58", sorted((a | b) & set(P58)))
    R = {r["name"]: r for r in map(json.loads, open(out))}
    for v in ("sq", "eq"):
        d = []; n = 0
        for p in P58:
            x, y = R[f"{p}-p_org"], R[f"{p}-p_{v}"]
            if x["status"] == y["status"] == "optimal":
                n += 1
                if (x["objective"], x["nodes"]) != (y["objective"], y["nodes"]): d.append((p, x["objective"], x["nodes"], y["objective"], y["nodes"]))
        print("P58", v, "両方 60 秒で最適", n, "答えかノード数が違う", d, "当たり", [p for p in P58 if any(hit(f"{p}-p_{v}"))])
