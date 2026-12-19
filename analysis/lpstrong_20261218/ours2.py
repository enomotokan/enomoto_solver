"""当方の前処理の後の LP の値を、クリーク行の拡張と ROWCLEAN の後の問題で測り直す (analysis/lpstrong_20261218 の段 1)。
measure.py の ours は `ENOMOTO_MIP_DEBUG_PRESOLVED_MPS` (src/mip/mod.rs の `report_outer_components`、前処理の直後) の問題で、
その後に既定で入るクリーク行の拡張 (`extend_clique_rows`)・ROWCLEAN を通っていない。ここでは `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2`
(クリーク行の拡張と ROWCLEAN の後、SMS の行・対称性の行の前) で書き出した問題の LP を HiGHS で (前処理なし) 解く。
使い方 (リポジトリの根から): PYTHONPATH=<highspy 1.16.1> python3 analysis/lpstrong_20261218/ours2.py 問題 [...]
  → OUT (既定 res_ours2.jsonl) に 1 行ずつ (同じ問題は飛ばす)。問題は pre/<問題>.ours2.mps (コミットしない)。
注意: `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2` の書き出し (src/mip/mod.rs の `dump_mps`) は目的の定数項 (offset) を書かない。
クリーク行の拡張と ROWCLEAN は列を固定しないので、定数項は前処理の直後 (measure.py の pre/<問題>.ours.mps、`write_mps` は書く) と同じ
(列の数がそろうことを確かめた)。`--fix` で、まだ直していない行に pre/<問題>.ours.mps の定数項を足す
(`ours2_lp` = 書き出した問題の LP の値 (元の向き)、`ours2_off` = 足した定数項 (元の向き)、`ours2` = 直した値)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(D))
sys.argv, _args = sys.argv[:1], sys.argv[1:]
import measure as ms  # noqa: E402  (measure は読み込むと引数の問題を測るので、引数を外してから読む)
OUT = D / os.environ.get("OUT", "res_ours2.jsonl")


def dump2(p, mps):
    f = ms.PRE / f"{p}.ours2.mps"
    t0 = time.time()
    if not f.exists():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=str(f) + ".part", ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
        cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(ms.TL), "--threads", "1"]
        pr = subprocess.Popen(cmd, cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        part = Path(str(f) + ".part")
        last = -1
        # dump_mps は名前を変えずに書くので、大きさが 3 秒変わらなくなるか、求解が終わるまで待つ
        while time.time() - t0 < ms.TL + 60:
            if part.exists():
                sz = part.stat().st_size
                if sz == last and sz > 0:
                    break
                last = sz
                time.sleep(3)
                continue
            if pr.poll() is not None:
                break
            time.sleep(0.5)
        if pr.poll() is None:
            pr.kill(); pr.wait()
        if part.exists() and part.stat().st_size > 0:
            part.rename(f)
    tpre = time.time() - t0
    return f if f.exists() else None, round(tpre, 1)


def main(probs):
    import highspy
    done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
    for p in probs:
        if p in done:
            continue
        mps = ms.rb.fetch(p, WT / ".miplib_cache")
        g = highspy.Highs(); g.setOptionValue("output_flag", False); g.readModel(str(mps))
        sense_max = g.getLp().sense_ == highspy.ObjSense.kMaximize
        f, tpre = dump2(p, mps)
        row = {"problem": p, "ours2": None, "ours2_st": "no dump", "ours2_s": tpre}
        if f is not None:
            v, st = ms.hlp(f, sense_max)
            row.update(ours2=v, ours2_st=st)
        with open(OUT, "a") as fo:
            fo.write(json.dumps(row) + "\n")
        print(p, row["ours2"], row["ours2_st"], flush=True)


def offset(p):
    """pre/<問題>.ours.mps の目的の定数項 (最小化の形、`write_mps` は RHS の obj に -offset を書く)"""
    f = ms.PRE / f"{p}.ours.mps"
    if not f.exists():
        return None
    inr = False
    for l in open(f):
        if l.startswith("RHS"):
            inr = True
            continue
        if inr:
            if not l.startswith(" "):
                break
            t = l.split()
            if len(t) >= 3 and t[1] == "obj":
                return -float(t[2])
    return 0.0


def offset2(p, mps):
    """`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2` の書き出しの時の定数項を、`dump_mps` が標準エラーに出す行 (objective offset) から読む
    (前処理を書き出しまで回して止める。書き出したファイルは捨てる)"""
    import re, tempfile
    with tempfile.TemporaryDirectory() as td:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=str(Path(td) / "x.mps"), ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
        cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(ms.TL), "--threads", "1"]
        pr = subprocess.Popen(cmd, cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        off = None
        for l in pr.stderr:
            m = re.search(r"presolved problem written to .* \(objective offset (\S+)\)", l)
            if m:
                off = float(m.group(1)); break
        if pr.poll() is None:
            pr.kill()
        pr.wait()
    return off


def fix2(probs):
    """`--fix2`: 定数項を書き出しの時の値 ([`offset2`]) で直す (`--fix` の前処理の直後の定数項は、seymour などで段の間に変わっていて合わない)"""
    rows = [json.loads(l) for l in OUT.read_text().splitlines() if l.strip()]
    sense = {r["problem"]: r["max"] for r in map(json.loads, open(D / "res.jsonl"))}
    for r in rows:
        if probs and r["problem"] not in probs:
            continue
        if r.get("ours2_off2_done") or r["ours2"] is None:
            continue
        lp = r.get("ours2_lp", r["ours2"])
        off = offset2(r["problem"], ms.rb.fetch(r["problem"], WT / ".miplib_cache"))
        if off is None:
            r["ours2_st"] += " (no offset2)"; continue
        adj = -off if sense[r["problem"]] else off
        r["ours2_lp"], r["ours2_off"], r["ours2"], r["ours2_off2_done"] = lp, adj, lp + adj, True
        OUT.write_text("".join(json.dumps(x) + "\n" for x in rows))
        print(r["problem"], adj, r["ours2"], flush=True)


def fix():
    rows = [json.loads(l) for l in OUT.read_text().splitlines() if l.strip()]
    sense = {r["problem"]: r["max"] for r in map(json.loads, open(D / "res.jsonl"))}
    n = 0
    for r in rows:
        if "ours2_off" in r or r["ours2"] is None:
            continue
        off = offset(r["problem"])
        if off is None:
            r["ours2_off"] = None; r["ours2_st"] += " (no offset)"; continue
        adj = -off if sense[r["problem"]] else off
        r["ours2_lp"], r["ours2_off"], r["ours2"] = r["ours2"], adj, r["ours2"] + adj
        n += 1
    OUT.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"直した行 {n} / {len(rows)}")


if __name__ == "__main__":
    if _args[:1] == ["--fix2"]:
        fix2(set(_args[1:]))
    elif _args == ["--fix"]:
        fix()
    else:
        main(_args)
