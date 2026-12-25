"""行・列の多い MIP での b2 の 3 個の害の確かめ (HEAD5): python3 big3.py [腕,腕] → res_big3.jsonl (続きから回る)。`python3 big3.py sum [腕,...]` で表。
4T・120 秒・種 1〜3、直列、腕の順は組ごとに入れ替え。new = 既定、old = 3 個だけ前の形 (`0,b1`)。切り分けの腕は値の名 (`crow1` など) = b1 + その値だけ。
`BIG_P=co-100,rail01 BIG_S=4,5` で問題・種を変える (種 4〜8 は種 1〜3 で新しい側の解が悪い組のあった 3 問の測り直し)。
根の終わりはログの `SHRINK root end` (なければ「木に入らず」)、RSS は子の rusage の最大。"""
import gzip, json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]; OUT = D / "res_big3.jsonl"; L = D / "logs_big3"
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
P = "app1-2 s250r10 map16715-04 uccase9 co-100 supportcase10 physiciansched6-2 uccase12 rail01".split(); S = (1, 2, 3)
if os.environ.get("BIG_P"): P = os.environ["BIG_P"].split(",")
if os.environ.get("BIG_S"): S = tuple(map(int, os.environ["BIG_S"].split(",")))
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
SUM = sys.argv[1:2] == ["sum"]; AR = sys.argv[2 if SUM else 1:]; A = AR[0].split(",") if AR else ["new", "old"]
if not SUM:
    L.mkdir(exist_ok=True); done = {(r["p"], r["s"], r["a"]) for r in R}; src = subprocess.run(["git", "-C", str(W), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
    env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_THREADS": "4"}
    for s in S:
        for i, p in enumerate(P):
            for a in A if (i + s) % 2 else A[::-1]:
                if (p, s, a) in done: continue
                env = env0 | {"ENOMOTO_T_MIP_SEED": str(s)} | ({} if a == "new" else {"ENOMOTO_MIP_NOCONST": "0,b1" + ("" if a == "old" else "," + a)})
                o, e = L / "o.tmp", L / "e.tmp"
                with open(o, "w") as fo, open(e, "w") as fe:
                    q = subprocess.Popen([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, W / ".miplib_cache")), "--time-limit", "120", "--threads", "4"], env=env, stdout=fo, stderr=fe, cwd="/")
                    _, st, ru = os.wait4(q.pid, 0)
                ls = o.read_text().strip().splitlines(); t = o.read_text() + e.read_text(errors="replace")
                x = json.loads(ls[-1]) if ls and ls[-1].startswith("{") else {"status": "crash", "rc": st}
                m = re.findall(r"SHRINK root end: restart (\d+), t ([\d.]+)s", t); rd = re.findall(r"^MIP: cut round (\d+):", t, re.M)
                with gzip.open(L / f"{p}_{a}_s{s}.log.gz", "wt") as f: f.write(t)
                r = {"p": p, "s": s, "a": a, "src": src, "root_end": float(m[0][1]) if m else None, "restarts": len(m), "rounds": len(rd), "rss_mb": ru.ru_maxrss // 1024, "result": x}
                with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
                print(p, s, a, x["status"], round(x.get("time") or 0), "根", r["root_end"], "節", x.get("nodes"), x.get("objective"), x.get("bound"), r["rss_mb"], flush=True)
    print("big3 全部終わり")
T = {(r["p"], r["s"], r["a"]): r for r in R}
if SUM:
    f = lambda v: "—" if v is None else f"{v:.7g}"
    print("| 問題 | 種 | 腕 | 状態 | 秒 | 根の LP 秒 | 根の終わり | ラウンド | ノード | 解 | 下界 | RSS (MB) |\n|" + "---|" * 12)
    for p in P:
        for s in S:
            for a in A:
                if (p, s, a) in T:
                    r = T[p, s, a]; x = r["result"]
                    print(f"| {p} | {s} | {a} | {x['status']} | {x.get('time') or 0:.0f} | {x.get('root_lp_time') or 0:.1f} | {r['root_end'] if r['root_end'] is not None else '木に入らず'} | {r['rounds']} | {x.get('nodes')} | {f(x.get('objective'))} | {f(x.get('bound'))} | {r['rss_mb']} |")
