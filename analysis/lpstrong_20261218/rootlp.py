"""当方の根の最初の LP の値を、求解のログ (`ENOMOTO_MIP_LOG`) の `MIP: root LP <値>` の行から読む (analysis/lpstrong_20261218 の段 1)。
使い方 (リポジトリの根から): PYTHONPATH=<highspy 1.16.1> python3 analysis/lpstrong_20261218/rootlp.py 問題 [...]  → res_root.jsonl に 1 問 1 行 (同じ問題は飛ばす)。
ours2.py の書き出し (DUMP_PRESOLVED2) の値は、固定した列を消して定数項が入らない問題・成分の子で上書きされた問題 (15 問) で使えないので、
その代わりに使う。値は src/mip/solver.rs の `root_obj` (= LP の値 + 定数項) で、前処理・クリーク行の拡張に加えて、対称性の行 (SMS など)・
LP による固定も入った根の最初の LP (カットの前)。そのため HiGHS・SCIP の「前処理の後の LP」よりは締まる側に寄りうる。
成分に分けた問題 (ログに `COMPSPLIT:` が先に出る) は最初の子の値なので、`split` を付けて比べない。1 スレッド、TL 秒 (既定 300) で止める。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = float(os.environ.get("TL", "300"))
OUT = D / "res_root.jsonl"
PAT = re.compile(r"^MIP: root LP (-?[0-9.]+e[-+]?[0-9]+) \(")


def root_lp(mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
    cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"]
    t0 = time.time()
    pr = subprocess.Popen(cmd, cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
    r = {"root": None, "split": False}
    for line in pr.stderr:
        if line.startswith("COMPSPLIT:"):
            r["split"] = True
        m = PAT.match(line)
        if m:
            r["root"] = float(m.group(1))
            break
        if time.time() - t0 > TL + 60:
            break
    if pr.poll() is None:
        pr.kill()
    pr.wait()
    r["s"] = round(time.time() - t0, 1)
    return r


def main(probs):
    done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
    for p in probs:
        if p in done:
            continue
        r = {"problem": p, **root_lp(rb.fetch(p, WT / ".miplib_cache"))}
        with open(OUT, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(r, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
