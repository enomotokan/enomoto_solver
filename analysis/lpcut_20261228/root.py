"""(1) 根の終わりの下界と固定: python root.py <版> <結果.jsonl> <並列> [腕...]。済んだ (問題, 腕) は飛ばす。
腕の末尾の ! は、最適値 (わずかに緩めたもの) を打ち切り値に入れた走。根の終わり (木の始め) か再スタートの後の根の始めで止める"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

M = Path(__file__).resolve().parents[2]
HIT = "p200x1188c drayage-25-23 dcmulti comp21-2idx blend2 mc11 misc07 cost266-UUE neos-1456979 nexp-150-20-8-5 neos-3656078-kumeu dws008-01 app1-2".split()
S = {t[1]: float(t[2]) for t in (l.split() for l in open(M / "scripts/miplib2017-v31.solu")) if len(t) > 2}
CTL = "rout qnet1 p0201 roll3000 10teams fiber timtab1 ran14x18-disj-8 neos-860300 germanrr".split()

if __name__ == "__main__":
    ver, out, par, arms = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4:] or ["n", "a", "s", "h", "sq", "n!", "s!", "h!"]
    done = {(r["p"], r["arm"]) for r in map(json.loads, out.open())} if out.exists() else set()

    def one(t):
        p, a = t
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ver, ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LPCUT=a.rstrip("!") + "X", ENOMOTO_MIP_LPCUT_OPT=repr(S[p]))
        if a.endswith("!"):  # 23 問はすべて最小化
            env["ENOMOTO_MIP_CUTOFF"] = repr(S[p] + 1e-6 * max(1.0, abs(S[p])))
        cmd = [sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{p}.mps"), "--time-limit", "900", "--threads", "1"]
        try:
            e = subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/", timeout=1000).stderr
        except subprocess.TimeoutExpired as ex:
            e = (ex.stderr or b"").decode(errors="replace")
        rs = []
        for l in e.splitlines():
            if l.startswith("LPCUT {"):
                try:
                    rs.append(json.loads(l[6:]))
                except ValueError:
                    pass
        return dict(p=p, arm=a, ends=[r for r in rs if "end" in r], exit=next((r for r in rs if "exit" in r), None), rounds=[r for r in rs if "round" in r], tail="" if rs else e[-300:])

    jobs = [(p, a) for p in HIT + CTL for a in arms if (p, a) not in done]
    with ThreadPoolExecutor(par) as ex, out.open("a") as f:
        for r in ex.map(one, jobs):
            f.write(json.dumps(r) + "\n")
            f.flush()
    print("終わり", len(jobs))
