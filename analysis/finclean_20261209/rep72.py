"""fuzz_bigbound の rc 種 72 (4T で 1 回誤答) を何回も解く: python rep72.py 回数 [種]。外の ENOMOTO_* はそのまま使う。"""
import collections, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
_argv = sys.argv; sys.argv = [_argv[0], "0"]
import mip_fuzz_bigbound as fb  # noqa: E402
sys.argv = _argv
K = int(sys.argv[1]); seed = int(sys.argv[2]) if len(sys.argv) > 2 else 72
lp, upb = fb.gen(seed, "rc")
c = collections.Counter()
for k in range(K):
    st, ov, x = fb.ours(lp, upb)
    c[(st, ov)] += 1
env = {k: v for k, v in os.environ.items() if k.startswith("ENOMOTO_")}
print(seed, env, dict(c), flush=True)
