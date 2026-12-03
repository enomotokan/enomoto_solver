"""240 問で ENOMOTO_MIP_SMS=p の検出 (位置の行を足すか) を見る: python analysis/rel240b_20261203/scan_sms.py [出力 (既定 scan_sms.jsonl)] [--cleanup]
(analysis/deep_murg_20261203/scan_p.py の写し。1 スレッド、ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM=1 で前処理と対称性の探しの後で止める)。
行: {"problem", "sms": [[機械の数, 仕事の数, 足した位置の行の数], ...] (再スタートごと), "secs", "rc"}。足した行が 1 本以上の問題を「働く」とし、
sms 構成はその問題だけ測る (ほかは new_def と同じ道。plan.py が scan_sms.jsonl を読む)。止めても同じコマンドで続きから回る。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
_a = [x for x in sys.argv[1:] if not x.startswith("--")]
out = D / (_a[0] if _a else "scan_sms.jsonl")
done = {json.loads(l)["problem"] for l in out.read_text().splitlines() if l.strip()} if out.exists() else set()
for p in json.loads((D / "problems.json").read_text())["all"]:
    if p in done: continue
    had = (WT / ".miplib_cache" / f"{p}.mps").exists()
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_SMS="p", ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=1200)
        m, rc = re.findall(r"SMS: (\d+) machines \((\d+) jobs\), (\d+) position rows", r.stderr), r.returncode
    except subprocess.TimeoutExpired:
        m, rc = [], "timeout"
    rec = {"problem": p, "sms": [[int(x) for x in t] for t in m], "secs": round(time.time() - t0, 1), "rc": rc}
    with open(out, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)
    # `--cleanup`: この走査のために取った問題のファイルは消す (台の容量を使い切らないように)
    if "--cleanup" in sys.argv and not had:
        mps.unlink(missing_ok=True)
