"""試作 `ENOMOTO_MIP_LEROWINF` の両腕 (off・on、同じ .so) を続けて直列に比べる。最大の常駐メモリも記録する (8.4 節)。
python3 infab.py run <python/> <結果.jsonl> <秒> <スレッド数> <並び:種,..> <問題,..> [NAME=値,..]   … 並びは x1 (元)・q1・q2 (両腕とも ENOMOTO_MIP_REORDER=0)。済んだ組は飛ばす。
  始める腕は組ごとに入れ替える。札ありの値は環境変数 INFAB_ON (省けば 1)。NAME=値 は両腕に足す環境変数で、付けると標準エラーを <結果.jsonl>.log/ に残す
python3 infab.py sum <結果.jsonl> [<並び:種,..>]   … スレッド数ごとの (秒 + 10) の比、問題の塊のブートストラップ 95%、解けた数、目的値の食い違い"""
import json, math, os, random, subprocess, sys, tempfile, time
R = "/home/user/enomoto_solver"; A = sys.argv
if A[1] == "run":
    P, O, TL, T, QS, PR = A[2], A[3], float(A[4]), A[5], [x.split(":") for x in A[6].split(",")], A[7].split(","); EX = dict(x.split("=") for x in A[8].split(",")) if len(A) > 8 else {}
    G = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=R, capture_output=True, text=True).stdout.strip() + "/measuring"
    open(G, "w").write(f"pid {os.getpid()}\nwhat infab {O}\n")  # push_checked.sh が計測中は止まる印
    done = {(d["p"], d["q"], d["seed"], d["t"], d["arm"], d["tl"]) for d in map(json.loads, open(O))} if os.path.exists(O) else set()
    for iq, (q, sd) in enumerate(QS):
        for i, p in enumerate(PR):
            for a in (("off", "on") if (i + iq + int(T) // 4) % 2 == 0 else ("on", "off")):
                if (p, q, sd, T, a, TL) in done: continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=P, ENOMOTO_T_MIP_SEED=sd, ENOMOTO_MIP_LEROWINF=os.environ.get("INFAB_ON", "1") if a == "on" else "0", **EX)
                if q != "x1": env["ENOMOTO_MIP_REORDER"] = "0"
                f = f"{R}/.miplib_cache/{p}{'' if q == 'x1' else '__' + q}.mps"
                with tempfile.TemporaryFile("w+") as so, tempfile.TemporaryFile("w+") as se:
                    pr = subprocess.Popen([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", str(TL), "--threads", T], env=env, stdout=so, stderr=se, cwd="/")
                    _, st, ru = os.wait4(pr.pid, 0); so.seek(0); se.seek(0); so, se = so.read(), se.read()
                d = next((json.loads(l) for l in reversed(so.splitlines()) if l.startswith("{")), {"status": "crash", "err": f"st {st} " + se[-300:]})
                x = dict(p=p, q=q, seed=sd, t=T, arm=a, tl=TL, status=d.get("status"), time=d.get("time"), nodes=d.get("nodes"), obj=d.get("objective"), bound=d.get("bound"), rss_mb=ru.ru_maxrss // 1024, panic=se.count("panicked"), err=d.get("err"))
                if EX: os.makedirs(O + ".log", exist_ok=True); open(f"{O}.log/{p}_{q}_{sd}_{T}_{a}.err", "w").write(se)
                with open(O, "a") as g: g.write(json.dumps(x, ensure_ascii=False) + "\n")
                print(p, q, sd, T, a, x["status"], x["time"], x["nodes"], x["obj"], x["rss_mb"], flush=True)
    os.remove(G); print("RUNDONE")
else:
    W = {tuple(x.split(":")) for x in A[3].split(",")} if len(A) > 3 else None; D = {}; Z = {}
    for d in map(json.loads, open(A[2])):
        if d["status"] not in ("optimal", "time_limit") or d["panic"]: print("異常", d)
        if d["status"] == "optimal": Z.setdefault(d["p"], []).append(d["obj"])
        if W is None or (d["q"], d["seed"]) in W: D[d["p"], d["q"], d["seed"], d["t"], d["arm"]] = d
    for p, z in Z.items():
        if max(z) - min(z) > 1e-4 * max(1, abs(z[0])): print("目的値の食い違い", p, sorted(set(z)))
    t = lambda d: min(d["time"], d["tl"]) if d["status"] == "optimal" else d["tl"]; g = lambda v: math.exp(sum(v) / len(v))
    for T in sorted({k[3] for k in D}):
        L = {}
        for p, q, s, th, a in D:
            if th == T and a == "off" and (p, q, s, th, "on") in D: L.setdefault(p, {})[q + ":" + s] = (D[p, q, s, th, "off"], D[p, q, s, th, "on"])
        m = {p: sum(math.log((t(y) + 10) / (t(x) + 10)) for x, y in v.values()) / len(v) for p, v in L.items()}; M = list(m.values()); r = random.Random(1)
        b = sorted(g([r.choice(M) for _ in M]) for _ in range(4000)); s = lambda i: sum(v[i]["status"] == "optimal" for w in L.values() for v in w.values())
        print(f"\n{T}T: {len(M)} 問 {sum(map(len, L.values()))} 組、比 {g(M):.3f} [{b[100]:.3f}, {b[3899]:.3f}]、解けた {s(0)} → {s(1)}\n\n| 問題 | 比 | 並び:種 = 秒 (ノード) 札なし → 札あり | 時間切れの下界 |\n|---|---:|---|---|")
        for p in sorted(m, key=m.get):
            c = lambda d: (f"{d['time']:.1f}" if d["status"] == "optimal" else "—") + f" ({d['nodes']})"
            print(f"| {p} | {math.exp(m[p]):.3f} | " + "、".join(f"{k} = {c(x)} → {c(y)}" for k, (x, y) in L[p].items()) + " | " + "、".join(f"{k} {x['bound']:.6g} → {y['bound']:.6g}" for k, (x, y) in L[p].items() if "time_limit" in (x["status"], y["status"]) and None not in (x["bound"], y["bound"])) + " |")
