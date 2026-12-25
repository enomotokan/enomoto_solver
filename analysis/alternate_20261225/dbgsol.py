"""試作のカットが既知の解を切らないかの確かめ: (pathcut_20261225/dbgsol.py の写し、腕だけ違う) python3 dbgsol.py <出力.jsonl> <並列> [問題,...]
当方の前処理の後の問題 (DEBUG_DUMP_PRESOLVED3) を HiGHS で 40 秒 (環境変数 HTL) まで解き (最適でなくても整数解があればよい)、その解をデバッグ解として渡して
当方を 40 秒回す。`INTVUB_CHECK` で仕上げを通った候補のカットを全部、デバッグ解で確かめる (LP に加えた行も)。切った行の数 (viol) が 0 なら合格。"""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent; WT = D.parents[1]; OUT = Path(sys.argv[1])
P = sys.argv[3].split(",") if len(sys.argv) > 3 else "neos-5107597-kakapo istanbul-no-cutoff net12 beasleyC3 lotsize tr12-30 icir97_tension app1-1 dws008-01 neos-1456979 supportcase26 milo-v12-6-r2-40-1 timtab1 neos17 ran14x18-disj-8 swath1 swath3 neos-911970 h80x6320d p200x1188c mc11 sp150x300d 50v-10 neos-3627168-kasai".split()
X = {"ENOMOTO_T_MIP_HGS_PLUNGE_NODES": "5", "ENOMOTO_T_MIP_HCM_PLUNGE_NODES": "5"}; ARMS = {"def": {}, "alt1": {"ENOMOTO_MIP_ALTROOT": "1"}, "altx": {"ENOMOTO_MIP_ALTROOT": "x", **X}}
def ours(p, ex, tl):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", **ex)
    return subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(tl), "--threads", "1"], capture_output=True, text=True, errors="replace", env=env, timeout=tl * 3 + 60)
def one(p):
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPD")) as t:
        f = f"{t}/pre.mps"; ours(p, {"ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3": f, "ENOMOTO_MIP_DEBUG_STOP_PRESOLVED": "1"}, 60)
        if not os.path.exists(f): print(p, "書き出しなし", flush=True); return
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", float(os.environ.get("HTL", "40"))); h.readModel(f); h.run()
        x = list(h.getSolution().col_value); st = str(h.getModelStatus()).split(".")[-1]
        if h.getInfo().primal_solution_status != 2: print(p, "HiGHS の解なし", st, flush=True); return
        lp = h.getLp(); x = [float(round(v)) if i < len(lp.integrality_) and str(lp.integrality_[i]).endswith("kInteger") else v for i, v in enumerate(x)]
        s = f"{t}/x.sol"; Path(s).write_text("\n".join(map(repr, x)) + "\n")
        for a, e in ARMS.items():
            r = ours(p, {"ENOMOTO_MIP_DEBUG_SOL": s, "ENOMOTO_MIP_INTVUB_CHECK": "1", **e}, 40); L = r.stderr.splitlines()
            red = next((l for l in L if "reduced objective" in l), None)
            chk = [tuple(map(int, re.search(r"checked (\d+) violated (\d+) .* (\d+) \(outside\)", l).groups())) for l in L if "candidates checked" in l]
            # 再スタートで作り直した問題にデバッグ解が残っていなければ (暫定解と同じ値の解は、打ち切り値による固定で外れてよい)、その後の比べは意味がないので別に数える
            cut = [i for i, l in enumerate(L) if "reduced objective" in l and "feasible false" in l]
            late = sum("violated by the debug solution" in l for l in L[cut[0]:]) if cut else 0
            v = [l for l in (L[:cut[0]] if cut else L) if "violated by the debug solution" in l]
            # 学習の行 (pool row) は、打ち切り値がデバッグ解の目的より良くなった後ならデバッグ解を外してよい (それより良い解だけを探すため)。別に数える
            m = [re.search(r"pool row .*debug obj (\S+), prune limit ([^)\s]+)", l) for l in v]
            pr = [l for l, q in zip(v, m) if q and float(q[1]) >= float(q[2])]; v = [l for l in v if l not in pr]
            js = [l for l in r.stdout.splitlines() if l.startswith("{")]; q = json.loads(js[-1]) if js else {"status": "crash"}
            row = dict(p=p, arm=a, highs=st, red=red, turns=sum("ALTROOT turn" in l for l in L), warn=sum("ALTROOT WARNING" in l for l in L), dbg=(B := [l for l in L if "MIP_DEBUG_SOL" in l and "reduced objective" not in l and "INTVUB_CHECK" not in l])[:20], ndbg=len(B), checked=max((c[0] for c in chk), default=0), outside=max((c[2] for c in chk), default=0), viol=len(v), pruned_rows=len(pr), after_lost=late, ex=v[:3], status=q.get("status"), obj=q.get("objective"))
            with open(OUT, "a") as o: o.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(p, a, st, (red or "")[-16:], row["checked"], row["outside"], "viol", len(v), "turns", row["turns"], "warn", row["warn"], "dbg", row["ndbg"], q.get("status"), q.get("objective"), flush=True)
with ThreadPoolExecutor(int(sys.argv[2])) as ex: list(ex.map(one, P))
