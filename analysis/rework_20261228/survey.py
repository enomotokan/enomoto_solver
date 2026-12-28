"""1T・種 1・短い上限の perf (cpu-clock、自分の分だけ) で、関数の名前から時間の主な所を大まかに分ける (問題を選ぶためだけ。秒は並列なので使わない)。
python3 survey.py run <版の python/> <出力の場所> <秒> <同時に回す本数> <問題,..>  /  python3 survey.py sum <出力の場所>"""
import glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
R = "/home/user/enomoto_solver"; PERF = sorted(glob.glob("/usr/lib/linux-tools/*/perf"))[-1]
KIND = [("LCG", r"mip::lcg"), ("対称性", r"symmetr|orbit|mip::sym|automorph|refine"), ("前処理", r"presolve|mip::probing|reduce|dominat|coeftight|enumerate_rows|probe|implint"),
        ("分離", r"mip::cuts|mip::separation|separate|zerohalf|cmir|clique|network|path_aggreg|gomory|pool_violated|snf|mip::knap"),
        ("証明・節", r"apply_dual_proofs|proof_|conflict_pool|analyze|conflict"), ("伝播", r"mip::domain|propagate|tighten"),
        ("ヒューリスティクス", r"mip::fj|localmip|heurist|zi_round|round|alns|mip::fp"), ("内点法", r"interior_point|multifrontal|faer|gemm|metis|amd"),
        ("LP", r"simplex|slope_intercept|lu::|price")]
def kind(s): s = re.sub(r"\d+", "::", s); return next((k for k, r in KIND if re.search(r, s, re.I)), "他")  # 名前は v0 の生の形 (3mip6domain…)
def one(x):
    p, (P, O, TL) = x; f = f"{O}/{p}"
    if os.path.exists(f + ".txt"): return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=P, ENOMOTO_T_MIP_SEED="1")
    r = subprocess.run([PERF, "record", "-q", "-F", "199", "-o", f + ".data", "--", sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    o = subprocess.run([PERF, "report", "--no-children", "-F", "sample,symbol", "-t", "\t", "--stdio", "-i", f + ".data"], capture_output=True, text=True).stdout
    open(f + ".txt", "w").write(o); os.remove(f + ".data"); d = next((l for l in reversed(r.stdout.splitlines()) if l.startswith("{")), "{}"); open(f + ".json", "w").write(d); print(p, d[:90], flush=True)
if sys.argv[1] == "run":
    P, O, TL, J, PR = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), sys.argv[6].split(","); os.makedirs(O, exist_ok=True)
    with ThreadPoolExecutor(J) as ex: list(ex.map(one, [(p, (P, O, TL)) for p in PR]))
    print("SURVEYDONE")
else:
    K = [k for k, _ in KIND] + ["他"]; print("| 問題 | 秒 | ノード | " + " | ".join(K) + " | 上位 3 つ |\n|---|---:|---:|" + "---:|" * len(K) + "---|")
    for f in sorted(glob.glob(sys.argv[2] + "/*.txt")):
        S = []
        for l in open(f):
            t = l.rstrip("\n").split("\t")
            if len(t) == 2 and t[0].strip().isdigit(): S.append((int(t[0]), re.sub(r"^\[.\] ", "", t[1].strip())))
        T = sum(n for n, _ in S) or 1; d = json.loads(open(f[:-4] + ".json").read() or "{}"); c = {k: 0 for k in K}
        for n, s in S: c[kind(s)] += n
        print(f"| {os.path.basename(f)[:-4]} | {d.get('time') or 0:.0f} | {d.get('nodes')} | " + " | ".join(f"{100*c[k]/T:.0f}" for k in K) + " | " + "、".join(f"{re.sub(r'<_core::|_core::|::<.*','',s)[-45:]} {100*n/T:.0f}" for n, s in S[:3]) + " |")
