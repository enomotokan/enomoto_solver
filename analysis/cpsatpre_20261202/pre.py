"""CP-SAT と当方の前処理だけを走らせ、段・rule ごとの量と前処理後の大きさを 1 問 1 行で取る。
使い方 (リポジトリの根で): python analysis/cpsatpre_20261202/pre.py [res.jsonl]
- 問題は analysis/cpsat_20261202/shards.json に出てくる 249 問 (実行不能が既知の問題を除いた、240 問と P の和)。
- CP-SAT (ortools 9.15.6755): model_builder で MPS を読み、`num_workers:1 random_seed:1 log_search_progress:true
  stop_after_presolve:true max_time_in_seconds:120`。MPModel から CP-SAT のモデルへ移す前に glop の LP 前処理が入る
  (ログの `glop::...Preprocessor` の行)。その後の CP-SAT の前処理の段 (`[DetectDominanceRelations]` などの行) と
  `Presolve summary` の rule ごとの回数を取る。
- 当方: 既定 (1 スレッド) を `ENOMOTO_MIP_LOG=1` で走らせ、`MIP: solving the root LP` が出たところで止める
  (根の前処理が済んだところ)。`MIP: presolve: rows a -> b, free columns c -> d, nonzeros e -> f` などの行を取る。
- 途中から再開できる (済んだ問題は飛ばす)。ソルバーは同時に 1 つ。ログ全体は logs/ に置く (コミットしない)。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res.jsonl"
LOG = D / "logs"; LOG.mkdir(exist_ok=True)
PROBS = sorted({r[0] for sh in json.loads((WT / "analysis/cpsat_20261202/shards.json").read_text())["shards"] for r in sh})

CPSAT = r"""
import sys
from ortools.linear_solver.python import model_builder as mb
m = mb.Model()
if not m.import_from_mps_file(sys.argv[1]):
    print("READ_ERROR"); sys.exit()
s = mb.Solver("sat"); s.enable_output(True)
s.set_solver_specific_parameters("num_workers:1 random_seed:1 log_search_progress:true stop_after_presolve:true max_time_in_seconds:120")
print("STATUS", s.solve(m).name, flush=True)
"""
NUM = lambda s: int(s.replace("'", ""))


def parse_cpsat(out):
    r = {"stages": {}, "rules": {}}
    g = re.search(r"initial problem dimensions: (\d+) rows, (\d+) columns, (\d+) entries", out)
    if g:
        r["mps"] = [int(x) for x in g.groups()]
    gl = re.findall(r"^\S*Preprocessor\s+(\d+) rows, (\d+) columns, (\d+) entries", out, re.M)
    if gl:
        r["glop"] = [int(x) for x in gl[-1]]
    for tag, key in (("Initial optimization model", "cp_init"), ("Presolved optimization model", "cp_pre")):
        i = out.find(tag)
        if i < 0:
            continue
        blk = out[i:].split("\n\n")[0] if key == "cp_init" else out[i:out.find("Stopped after presolve", i) if out.find("Stopped after presolve", i) > 0 else len(out)]
        v = re.search(r"#Variables: ([\d']+)", blk)
        cons = {m.group(1): NUM(m.group(2)) for m in re.finditer(r"^#(k\w+): ([\d']+)", blk, re.M)}
        terms = sum(NUM(m.group(1)) for m in re.finditer(r"#terms: ([\d']+)", blk)) + sum(NUM(m.group(1)) for m in re.finditer(r"#literals: ([\d']+)", blk))
        fixed = sum(NUM(m.group(1)) for m in re.finditer(r"^\s+- ([\d']+) fixed", blk, re.M))
        r[key] = {"vars": NUM(v.group(1)) if v else None, "cons": sum(cons.values()), "by_type": cons, "terms": terms, "fixed_listed": fixed}
    for m in re.finditer(r"^\s+([\d.e+-]+)s\s+([\d.e+-]+)d\s+\[(\w+)\](.*)$", out, re.M):
        st = r["stages"].setdefault(m.group(3), {"calls": 0, "secs": 0.0})
        st["calls"] += 1; st["secs"] += float(m.group(1))
        for kv in re.finditer(r"#(\w+)=([\d']+)", m.group(4)):
            st[kv.group(1)] = st.get(kv.group(1), 0) + NUM(kv.group(2))
    for m in re.finditer(r"- rule '(.+)' was applied ([\d']+) times?\.", out):
        r["rules"][m.group(1)] = NUM(m.group(2))
    a = re.search(r"- ([\d']+) affine relations were detected", out)
    r["affine"] = NUM(a.group(1)) if a else None
    sym = [l.strip() for l in out.splitlines() if l.startswith("[Symmetry]") and "Graph for" not in l and "computation done" not in l]
    r["symmetry"] = sym[:8]
    sp = re.findall(r"\[SAT presolve\] num removable Booleans: ([\d']+) / ([\d']+)", out)
    r["sat_removable"] = [NUM(x) for x in sp[0]] if sp else None
    for k in ("PresolvedNumVariables", "PresolvedNumConstraints", "PresolvedNumTerms"):
        m = re.search(k + r": (\d+)", out)
        r[k] = int(m.group(1)) if m else None
    m = re.search(r"^STATUS (\w+)", out, re.M)
    r["status"] = m.group(1) if m else None
    r["unsat"] = bool(re.search(r"INFEASIBLE|UNSAT", out))
    m = re.search(r"Starting presolve at ([\d.]+)s", out)
    return r


def run_cpsat(mps, p):
    t = time.time()
    try:
        pr = subprocess.run([sys.executable, "-c", CPSAT, str(mps)], capture_output=True, text=True, timeout=600)
        out = pr.stdout + "\n" + pr.stderr; rc = pr.returncode
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); rc = "timeout"
    (LOG / f"{p}.cpsat.log").write_text(out)
    r = parse_cpsat(out); r["wall"] = round(time.time() - t, 2); r["rc"] = rc
    return r


OURS = r"""
import sys
sys.path.insert(0, sys.argv[2] + "/scripts")
from pathlib import Path
import run_miplib_benchmark as rb
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = rb._read_our_model_compat(bh, Path(sys.argv[1]))
m.solve(None, False, 600.0, None, None, 1)
"""


def parse_ours(lines):
    # 成分に分けて解く経路 (COMPSPLIT) の後の `presolve: rows` は成分ごとの前処理なので presolve_comp に分ける
    r = {"presolve": [], "again": [], "presolve_comp": []}
    split = False
    for l in lines:
        if "MIP: COMPSPLIT:" in l:
            split = True
        m = re.search(r"MIP: presolve: rows (\d+) -> (\d+), free columns (\d+) -> (\d+), nonzeros (\d+) -> (\d+), postsolve steps (\d+)", l)
        if m:
            r["presolve_comp" if split else "presolve"].append([int(x) for x in m.groups()])
        m = re.search(r"presolve again after probing: rows (\d+) -> (\d+).*?(not used|used)", l)
        if m:
            r["again"].append([int(m.group(1)), int(m.group(2)), m.group(3)])
        m = re.search(r"parallel columns merged: (\d+) integer, (\d+) continuous", l)
        if m and not split:
            r["parcols"] = r.get("parcols", 0) + int(m.group(1)) + int(m.group(2))
        m = re.search(r"MIP: presolve: merged (\d+) parallel rows", l)
        if m and not split:
            r["parrows"] = r.get("parrows", 0) + int(m.group(1))
        m = re.search(r"MIP: probing: (\d+) equivalent binary pairs", l)
        if m and not split:
            r["equiv"] = max(r.get("equiv", 0), int(m.group(1)))
        m = re.search(r"MIP: probing: (\d+) of (\d+) binaries probed .*?, (\d+) fixed", l)
        if m and not split:
            r["probe_fixed_sum"] = r.get("probe_fixed_sum", 0) + int(m.group(3))
            r.setdefault("probe_first", [int(m.group(1)), int(m.group(2))])
        m = re.search(r"MIP: probing: (\d+) of (\d+) binaries probed .*?, (\d+) fixed, (\d+) bounds tightened, (\d+) implications", l)
        if m:
            r["probing"] = [int(x) for x in m.groups()]
        m = re.search(r"MIP: presolve: (\d+) dominated binaries fixed", l)
        if m:
            r["domfix"] = r.get("domfix", 0) + int(m.group(1))
        if "dominated binary fixings dropped" in l:
            r["domfix_dropped"] = True
        m = re.search(r"ROWCLEAN: dropped (\d+) of (\d+) rows", l)
        if m:
            r["rowclean"] = int(m.group(1))
        m = re.search(r"clique extension: (\d+) rows extended, (\d+) nonzeros added, (\d+) columns fixed, (\d+) duplicate and (\d+) dominated rows removed", l)
        if m:
            r["clqext"] = [int(x) for x in m.groups()]
        m = re.search(r"MIP: symmetry: (.*)", l)
        if m and ("none" in m.group(1) or "generators" in m.group(1) or "orbit" in m.group(1)):
            r.setdefault("symmetry", []).append(m.group(1)[:200])
        m = re.search(r"global fixed integers (\d+) of (\d+)", l)
        if m and "gfix" not in r:
            r["gfix"] = [int(m.group(1)), int(m.group(2))]
        m = re.search(r"MIP: solving the root LP \(([\d.]+)s\)", l)
        if m:
            r["t_root"] = float(m.group(1))
    return r


def run_ours(mps, p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
    t = time.time(); lines = []; stopped = False
    pr = subprocess.Popen([sys.executable, "-c", OURS, str(mps), str(WT)], cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        for l in pr.stderr:
            lines.append(l.rstrip("\n"))
            if "MIP: solving the root LP" in l:
                stopped = True; break
            if time.time() - t > 600:
                break
    finally:
        pr.kill(); pr.wait()
    (LOG / f"{p}.ours.log").write_text("\n".join(lines))
    r = parse_ours(lines); r["wall"] = round(time.time() - t, 2); r["reached_root"] = stopped
    return r


if len(sys.argv) > 2 and sys.argv[2] == "--reparse":
    # logs/ の当方のログを読み直して res.jsonl の ours の数えを書き直す (解き直さない)
    out = []
    for l in OUT.read_text().splitlines():
        rec = json.loads(l); o = rec["ours"]
        o.update(parse_ours((LOG / f"{rec['problem']}.ours.log").read_text().splitlines()))
        out.append(json.dumps(rec))
    OUT.write_text("\n".join(out) + "\n"); sys.exit()
done = set()
if OUT.exists():
    done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()}
for p in PROBS:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    rec = {"problem": p, "cpsat": run_cpsat(mps, p), "ours": run_ours(mps, p), "at": time.strftime("%m-%d %H:%M:%S")}
    with OUT.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    c, o = rec["cpsat"], rec["ours"]
    print(p, c.get("mps"), c.get("glop"), (c.get("cp_init") or {}).get("vars"), (c.get("cp_pre") or {}).get("vars"), c["wall"], o["presolve"][:1], o["wall"], flush=True)
