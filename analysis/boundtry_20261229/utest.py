"""決めた U の試しを 1 回だけ (段 S・L つき、直列): BT_PKG=... python3 utest.py 出力.jsonl 予算b 上限の秒 問題 U... (種 1〜3)
行「目的 <= U」を足した腕 row と、打ち切り値だけの腕 cut の両方。打ち切り値は try.py と同じ (格子なら U + 刻みの半分)"""
import json, sys, re
a = sys.argv[1:]; sys.argv = ["try.py", a[0]]
import importlib; T = importlib.import_module("try")
from objrow import objrow
n = a[3]; s = float(T.F(T.STEPS[n][0] or 0)); sg = -1 if objrow(T.WT / ".miplib_cache" / f"{n}.mps")[2] else 1; out = T.D / a[0]
M = T.WT / ".git/measuring"; M.write_text(f"pid {T.os.getpid()}\nwhat boundtry utest\n")
try:
    for u in map(float, a[4:]):
        for seed in "123":
            for arm in ("row", "cut"):
                cut = u + s / 2 if s >= 1e-4 * abs(u) else u
                r, e = T.solve(n, T.D / "log" / out.stem / f"{n}_{u}_{arm}_{seed}.txt", float(a[2]), T.LCGOFF | dict(ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_FORMSTAGE="xSL", ENOMOTO_T_MIP_BOUNDTRY_SECS=a[1], ENOMOTO_MIP_CUTOFF=repr(sg * cut)), repr(sg * u), arm)
                q = re.search(r"lcg closed (\w+) incumbent (.*) conflicts (\d+) lcg secs ([\d.]+)", e); c = re.findall(r"presolve: rows \d+ -> (\d+), free columns \d+ -> (\d+)", e)
                x = dict(problem=n, U=u, seed=int(seed), arm=arm, status=r["status"], secs=r["time"], obj=r["objective"], conf=q and int(q[3]), lcg=q and float(q[4]), rows_cols=c[-1] if c else None)
                print(x, flush=True); open(out, "a").write(json.dumps(x, ensure_ascii=False) + "\n")
finally: M.unlink(missing_ok=True)
