"""newold の新しい既定 (ad4170bd3) で 600 秒の上限を越えた回を ENOMOTO_MIP_LOG=1 で回し直し、越えた分の中身を分ける
(analysis/heurfp_20261128/s2/overlog.py の写し。親の依頼、2026-11-29)。新しい版の venv の python を ES_PY_NEW で渡し、新しい版の worktree で回す。
python overlog.py list → 対象の一覧。python overlog.py run → 回し直して overlog.jsonl に足す (止めても続きから)。python overlog.py summ → 表。
python overlog.py run --rev → 手伝い用: 対象を後ろから回して overlog_rev.jsonl に足す (overlog.jsonl と overlog_rev.jsonl の済んだ回は飛ばす。重なったら後の行を取る)。
- 対象: 240 問の結果 (res_*.jsonl) で、求解の中で 1 秒を越えた回 (result.time − 600 > 1)、900 秒で外から止めた回 (killed)、
  求解の外で 5 秒を越えた回 (wall − result.time > 5)。1 秒・5 秒は analysis/overrun240_20261127 の一覧 (list.py) と同じ区切り。
- 回し直す回: 求解の外だけで越えた回 (result.time − 600 ≤ 1、square41・square47 = 問題の読み込み、overrun240 2 節) は回し直さない。
  新しい既定 (new_t1・new_t4) の行だけを対象にする。
- 回し直しは同じ設定 (cfg.py)・同じ種・上限 600 秒・同じビルド (bb9540475)。ログは解き方を変えない。標準エラーは経過秒つきで logs/ (コミットしない)。
- 分け方: 越えた分 = (木の締めくくり `finish start` の時刻 − 期限) + 最後の研磨 (`ROOTPAR_PH f: final polish X s`) + 残り。
  時刻はログの実時間の刻みで数える (`finish start (X s)` の X は求解の中の時計で、根の作り直しなどで求解の時計とずれる回がある:
  neos-2075418-temuka では X 576.9 秒だが実際は期限の後)。期限の刻み = `solve returned … after Y s` の行の刻み − (Y − 600)。いちばん大きい部分で
  「研磨」「締めくくりまで」「その他」に分ける (新しい閾値はない)。止めた回は `finish start` の後に研磨の行が出なければ「研磨 (終わらない)」。"""
import glob, gzip, json, os, re, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
REV = "--rev" in sys.argv
PY = os.environ["ES_PY_NEW"]
OUT = D / ("ovnew_rev.jsonl" if REV else "ovnew.jsonl"); LG = D / "ovlogs"; LG.mkdir(exist_ok=True)


def targets():
    last = {}
    for f in sorted(glob.glob(str(D / "res_s*.jsonl"))):
        for l in open(f):
            if l.strip():
                r = json.loads(l)
                if r["cfg"].startswith("new_") and (r["result"].get("status") != "crash" or (r["problem"], r["cfg"], r["seed"]) not in last):
                    last[(r["problem"], r["cfg"], r["seed"])] = r
    out = []
    for k, r in sorted(last.items()):
        t = r["result"].get("time"); st = r["result"].get("status")
        if st == "killed" or (t is not None and (t - r["tl"] > 1 or r["wall"] - t > 5)):
            out.append((k, r))
    return out


def rerun_targets():
    T = [(k, r) for k, r in targets() if r["result"].get("status") == "killed" or r["result"]["time"] - r["tl"] > 1]
    g = {}
    for (p, cfg, seed), r in T: g.setdefault((p, cfg.split("_")[1], seed), {})[cfg.split("_")[0]] = r
    out = []
    for (p, th, seed), m in sorted(g.items()):
        keep = list(m)
        out += [((p, f"{c}_{th}", seed), m[c]) for c in keep]
    return out


def run_one(p, cfg, seed, tl):
    mps = rb.fetch(p, WT / ".miplib_cache")
    th = "1" if cfg.endswith("_t1") else "4"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": th, "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1"})
    t0 = time.time(); killed = False
    pr = subprocess.Popen([PY, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    lines = []
    def pump():
        for l in pr.stderr: lines.append((time.time() - t0, l.rstrip("\n")))
    tp = threading.Thread(target=pump); tp.start()
    while pr.poll() is None:
        time.sleep(0.5)
        if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
    out, _ = pr.communicate(); tp.join(); wall = time.time() - t0
    with gzip.open(LG / f"{p}_{cfg}.log.gz", "wt") as g:
        for t, l in lines: g.write(f"{t:.2f}\t{l}\n")
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    fin = next((float(m.group(1)) for _, l in lines if (m := re.search(r"MIP: finish start \S+ \(([\d.]+)s\)", l))), None)
    pol = next((float(m.group(1)) for _, l in lines if (m := re.search(r"ROOTPAR_PH f: final polish ([\d.]+)s", l))), None)
    t_fin_wall = next((t for t, l in lines if "MIP: finish start" in l), None)
    ret = next(((t, float(m.group(1))) for t, l in lines if (m := re.search(r"MIP: solve returned \S+ after ([\d.]+)s", l))), None)
    t_dead_wall = ret[0] - (ret[1] - tl) if ret else None
    return {"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "wall": round(wall, 1), "finish_start": fin, "finish_start_wall": t_fin_wall,
            "final_polish": pol, "killed": killed, "deadline_wall": t_dead_wall}


def classify(r):
    t = r["result"].get("time"); tl = r["tl"]
    if r["killed"] or t is None:
        return "研磨 (終わらない)" if r["finish_start"] is not None and r["final_polish"] is None else "その他 (止めた)"
    over = t - tl
    if over <= 1:
        return "越えない"
    if r.get("deadline_wall") is not None and r.get("finish_start_wall") is not None:
        a = max(0.0, r["finish_start_wall"] - r["deadline_wall"])
    else:
        a = max(0.0, (r["finish_start"] or t) - tl)
    b = r["final_polish"] or 0.0; c = max(0.0, over - a - b)
    return max([("締めくくりまで", a), ("研磨", b), ("その他", c)], key=lambda x: x[1])[0]


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "list"
    T = targets()
    if mode == "list":
        for (p, cfg, seed), r in T:
            print(p, cfg, seed, r["result"].get("status"), r["result"].get("time"), r["wall"])
        print(len(T), "回")
        R = rerun_targets(); print("回し直す:", len(R), "回")
        for (p, cfg, seed), r in R: print("  ", p, cfg)
    elif mode == "reparse":
        # 前の形の行 (deadline_wall なし) に、logs/ のログから期限の刻みを足し直す (自分の台のログがある行だけ)
        for F in (D / "ovnew.jsonl", D / "ovnew_rev.jsonl"):
            if not F.exists(): continue
            rows = [json.loads(l) for l in open(F)]
            for r in rows:
                lg = LG / f"{r['problem']}_{r['cfg']}.log.gz"
                if r.get("deadline_wall") is None and lg.exists():
                    L = [(float(a), b) for a, b in (x.rstrip("\n").split("\t", 1) for x in gzip.open(lg, "rt") if "\t" in x)]
                    ret = next(((t, float(m.group(1))) for t, l in L if (m := re.search(r"MIP: solve returned \S+ after ([\d.]+)s", l))), None)
                    r["deadline_wall"] = ret[0] - (ret[1] - r["tl"]) if ret else None
            F.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    elif mode == "run":
        done = {(r["problem"], r["cfg"], r["seed"]) for F in (D / "ovnew.jsonl", D / "ovnew_rev.jsonl") if F.exists() for r in map(json.loads, open(F))}
        RT = rerun_targets()
        for (p, cfg, seed), r in (RT[::-1] if REV else RT):
            if (p, cfg, seed) in done: continue
            x = run_one(p, cfg, seed, r["tl"]); x["orig_time"] = r["result"].get("time"); x["orig_wall"] = r["wall"]
            with open(OUT, "a") as f: f.write(json.dumps(x, ensure_ascii=False) + "\n")
            print(p, cfg, x["result"].get("status"), x["result"].get("time"), x["finish_start"], x["final_polish"], classify(x), flush=True)
    else:
        last = {}
        for F in (D / "ovnew.jsonl", D / "ovnew_rev.jsonl"):
            if F.exists():
                for r in map(json.loads, open(F)):
                    # 後の行を取る。ただし crash (台のメモリ不足の -9) の行は、crash でない行を上書きしない
                    k = (r["problem"], r["cfg"], r["seed"])
                    if r["result"].get("status") == "crash" and k in last and last[k]["result"].get("status") != "crash": continue
                    last[k] = r
        R = [last[k] for k in sorted(last)]
        print("| 問題 | 設定 | 元の求解の秒 (wall) | 回し直しの求解の秒 (wall) | finish start | 最後の研磨 | 分類 |")
        print("|---|---|---:|---:|---:|---:|---|")
        cnt = {}
        for r in R:
            c = classify(r); cnt[c] = cnt.get(c, 0) + 1
            f = lambda v: "—" if v is None else f"{v:.1f}"  # noqa: E731
            print(f"| {r['problem']} | {r['cfg']} | {f(r['orig_time'])} ({r['orig_wall']}) | {f(r['result'].get('time'))} ({r['wall']}) | {f(r['finish_start'])} | {f(r['final_polish'])} | {c} |")
        print(); print("分類ごとの回数:", cnt)
