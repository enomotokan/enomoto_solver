"""HiGHS だけが根の終わりに解を持った (問題, スレッド) について、ours の根でサブ MIP・RENS が回ったかを見る (HEAD5 の追加の依頼 2026-12-12)。
python subdiag.py K → res2_sK.jsonl から組を選び、subdiag2_sK.jsonl に足す (再開できる)。ログの全文は logs_subdiag2/ (コミットしない)。
- 組: summ.py と同じ判定で res.jsonl から選ぶ (根の終わりに HiGHS に解があり ours にない組)。
- ours を詳しいログ (`ENOMOTO_MIP_LOG`) と `ENOMOTO_MIP_SUBMIP_VERBOSE` (サブ MIP の始め・終わり・ノード数の `SMT` 行) で、
  run.py と同じ環境 (種 1、120 秒、PHASE_INC・TRACE_INC) で回し、`root_heur_end` の行が出たら打ち切る (根の発見法の行が全部取れる)。
- 詳しいログを出すぶん、時刻は run.py の測りとわずかにずれる (どの手が回ったかを見るためのもの)。
"""
import json, os, re, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
TL = 120

if len(sys.argv) > 1 and sys.argv[1] == "--child":  # 子の側: verbose で 1 回解く
    sys.path.insert(0, str(WT / "scripts"))
    import run_miplib_benchmark as rb
    from enomoto_solver import benchmark_highs as bh
    m, _, _, _ = rb._read_our_model_compat(bh, Path(sys.argv[2]))
    r = m.solve(None, False, float(TL), None, None, int(sys.argv[3]))
    print(json.dumps({"status": r["status"], "objective": r["objective"], "nodes": r["nodes"]}), flush=True)
    sys.exit(0)

sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
K = int(sys.argv[1])
OUT = D / f"subdiag2_s{K}.jsonl"
LOGD = D / "logs_subdiag2"
LOGD.mkdir(exist_ok=True)
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()


def pairs():
    """summ.py の出力 (「{n}T で根の終わりに片方だけ…」の下の「- 問題: highs だけ」) から、根の終わりに HiGHS だけが解を持つ組を返す。"""
    out = subprocess.run([sys.executable, str(D / "summ.py"), str(D / f"res2_s{K}.jsonl")], capture_output=True, text=True).stdout
    res, th = [], None
    for l in out.splitlines():
        m = re.match(r"^(\d)T で根の終わりに片方だけ", l)
        if m: th = int(m.group(1))
        m = re.match(r"^- (\S+): highs だけ", l)
        if m and th: res.append((m.group(1), th))
    return res


def run(prob, th):
    mps = rb.fetch(prob, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_PHASE_INC": "1", "ENOMOTO_MIP_TRACE_INC": "1", "ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1",
                "ENOMOTO_MIP_SUBMIP_VERBOSE": "1", "ENOMOTO_MIP_LOG": "1", "OPENBLAS_NUM_THREADS": "1"})
    log = LOGD / f"{prob}_t{th}.log"
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(Path(__file__)), "--child", str(mps), str(th)], cwd=WT, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    lines, ev = [], threading.Event()
    def rd():
        for l in pr.stderr:
            lines.append(l)
            if l.startswith("MIP-PHASE root_heur_end"):
                ev.set()
    tr = threading.Thread(target=rd, daemon=True); tr.start()
    killed = None
    while pr.poll() is None:
        if ev.wait(0.2):
            time.sleep(0.2); pr.kill(); killed = "root_heur_end"; break
        if time.time() - t0 > TL + 60:
            pr.kill(); killed = "wall"; break
    pr.wait(); tr.join(5)
    log.write_text("".join(lines))
    return lines, killed, pr.returncode, round(time.time() - t0, 1)


def digest(lines):
    """サブ MIP・RENS に関わる行を拾う (根の終わりまで)。"""
    keys = ("root heuristic", "ROOTCAP h", "RENS", "RINS", "SUBFIX", "SMT ", "sub-MIP", "new incumbent")
    hit = [l.rstrip() for l in lines if any(k in l for k in keys)]
    ph = {}
    for l in lines:
        if l.startswith("MIP-PHASE "):
            _, n, t, z = l.split(); ph.setdefault(n, float(t))
    return {"phases": ph, "lines": hit[:200], "n_lines": len(hit)}


if __name__ == "__main__":
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            if l.strip():
                r = json.loads(l); done.add((r["problem"], r["threads"]))
    for prob, th in pairs():
        if (prob, th) in done:
            continue
        lines, killed, rc, wall = run(prob, th)
        d = digest(lines)
        row = {"problem": prob, "threads": th, "killed": killed, "returncode": rc, "wall": wall, "commit": COMMIT, **d}
        with OUT.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(prob, th, killed, d["n_lines"], wall, flush=True)
