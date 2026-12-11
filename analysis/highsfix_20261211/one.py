"""fuzz_smallcoef の 1 問を当方だけで解く (ログを見る用): python one.py 種"""
import sys
s = int(sys.argv[1]); sys.argv = [sys.argv[0], "0"]
import fuzz_smallcoef as F  # noqa: E402
lp = F.gen(s)
print("RESULT", F.ours(lp)[:2])
