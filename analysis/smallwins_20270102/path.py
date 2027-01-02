"""段 3a: 道筋が変わる問題を探す (秒は使わない。1T・種 1・元の並び)。
python3 path.py run <版の python/> <結果.jsonl> <同時の本数> <腕,..> [問題,..]  … 時間の上限は 300 秒として渡し、30 秒で自分の子だけを止める
  (上限を 30 秒として渡すと、上限に比例する根の予算が変わり、300 秒の走と道筋が変わるため)
道筋の印 (KEY に当たる行から秒を消したもの) のハッシュを 1 行ずつ `lines` に残す。ログそのものは残さない。集計は pathsum.py。"""
import hashlib, json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from arms import env_of
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(H)); MPS = "/home/user/mps_bench/"
def norm(l):
    l = re.sub(r"[-+]?\d+(\.\d+)?(e[-+]?\d+)?\s*(ms|us|µs|ns|s|sec|秒)\b", "T", l)
    return re.sub(r"\b(at=|secs=|t=|outer |solve |root |tree )\d+(\.\d+)?\b", r"\1T", l)
KEY = re.compile(r"^(TRSTAT: (due|tree start)|ROOTBD |MIP: SHRINK )")  # 節の数で出る行と根の段の行だけ。時刻で出る「nodes」の行と、札が自分で出す行は使わない
def one(a):
    p, arm = a
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=V, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", **env_of(arm))
    with tempfile.NamedTemporaryFile("w+", dir=TMP, errors="replace") as f:
        c = subprocess.Popen([sys.executable, f"{R}/analysis/rel240g_20261228/worker.py", "ours", MPS + p + ".mps", "300", "1", "1e-4"], env=env, stdout=subprocess.PIPE, stderr=f, text=True, cwd="/")
        try: out = c.communicate(timeout=30)[0]
        except subprocess.TimeoutExpired: c.kill(); out = c.communicate()[0]
        L = open(f.name, errors="replace").read().split("\n")[:-1]
    d = next((json.loads(l) for l in reversed(out.splitlines()) if l.startswith("{")), None)
    if os.environ.get("KEEP"): open(f"{os.environ['KEEP']}/{p}.{arm}.log", "w").write("\n".join(L))
    return dict(p=p, arm=arm, r=d, rc=c.returncode, n=len(L), lines=[hashlib.md5(norm(l).encode()).hexdigest()[:8] for l in L if KEY.match(l)])
if __name__ == "__main__":
    V, O, J, AR = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5].split(",")
    TMP = os.environ.get("TMPDIR", "/tmp"); S = json.load(open(H + "/sets.json"))["tune"]
    P = sys.argv[6].split(",") if len(sys.argv) > 6 else S
    assert not set(P) & set(json.load(open(H + "/sets.json"))["hold60"]), "判定用の問題は走らせない"
    done = {(d["p"], d["arm"]) for d in map(json.loads, open(O))} if os.path.exists(O) else set()
    with ThreadPoolExecutor(J) as ex, open(O, "a") as g:
        for d in ex.map(one, [(p, a) for p in P for a in AR if (p, a) not in done]): g.write(json.dumps(d) + "\n"); g.flush()
    print("RUNDONE")
