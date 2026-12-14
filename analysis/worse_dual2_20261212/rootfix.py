"""根のカットのループの間の大域の固定の数え (HEAD5 の依頼 2026-12-13): python analysis/worse_dual2_20261212/rootfix.py <問題,...> [スレッド数] [秒]
当方の既定で、診断 `ENOMOTO_MIP_GFIX_LOG` (整数列が大域的に固定されるたびに呼び出し元と時刻) を付けて解き、木に入るまでの固定を
段 (根の LP の前 / 根の LP からカットのループの終わりまでのラウンドごと / カットの後の根の段) と呼び出し元で分けて数える。
ログは logs/rootfix_<問題>_t<スレッド>.log.gz、まとめは rootfix.jsonl。"""
import collections, gzip, json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
probs = sys.argv[1].split(","); th = sys.argv[2] if len(sys.argv) > 2 else "1"; tl = sys.argv[3] if len(sys.argv) > 3 else "150"
for p in probs:
    log = D / "logs" / f"rootfix_{p}_t{th}.log.gz"
    if not log.exists():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_GFIX_LOG="1", OPENBLAS_NUM_THREADS="1")
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", tl, "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True)
        with gzip.open(log, "wt") as f:
            f.write(pr.stderr)
    txt = gzip.open(log, "rt").read().splitlines()
    # 木に入るまで (最初の TRSTAT tree start) の行だけ
    end = next((i for i, l in enumerate(txt) if l.startswith("TRSTAT: tree start")), len(txt))
    pre = txt[:end]
    t_rootlp = next((float(m.group(1)) for l in pre if (m := re.match(r"MIP: root LP [-0-9.e+]+ \(\d+ iters, ([0-9.]+)s\)", l))), None)
    rounds = [(int(m.group(1)), float(m.group(2))) for l in pre if (m := re.match(r"MIP: cut round (\d+): \d+ cuts .*\(([0-9.]+)s\)$", l))]
    loop_done = next((i for i, l in enumerate(pre) if l.startswith("MIP: cut loop done")), None)
    restart = [l[:200] for l in pre if l.startswith("MIP: restart check") or "ROOTRESTART" in l or l.startswith("MIP: ROOTSTOP")]
    fixes = []
    for i, l in enumerate(pre):
        m = re.match(r"GFIX t=([-0-9.naN]+) at=(\S+) j=(\d+) root=(\w+) sub=(\d+)", l)
        if m and m.group(5) == "0":
            fixes.append((i, float(m.group(1)), m.group(2).split("/")[-1]))
    # 段: 根の LP の行より前 / カットのループの終わりの行より前 (ラウンドは時刻で) / その後
    i_rootlp = next((i for i, l in enumerate(pre) if re.match(r"MIP: root LP [-0-9.e+]+ \(", l)), None)
    def stage(i, t):
        if i_rootlp is None or i < i_rootlp:
            return "before root LP"
        if loop_done is not None and i < loop_done:
            r = next((k for k, tt in rounds if t <= tt), rounds[-1][0] if rounds else -1)
            return f"cut round {r}"
        return "after cut loop"
    cnt = collections.Counter((stage(i, t), at) for i, t, at in fixes)
    by_stage = collections.Counter(stage(i, t) for i, t, at in fixes)
    row = {"problem": p, "threads": th, "nfix_before_tree": len(fixes), "rounds": len(rounds), "by_stage": dict(by_stage),
           "by_stage_at": {f"{s} | {a}": c for (s, a), c in sorted(cnt.items())}, "restart": restart}
    with open(D / "rootfix.jsonl", "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps(row, ensure_ascii=False, indent=1)[:3000])
