"""fuzz_slack.py の 1 問を、出力を捨てずに解く。使い方: ENOMOTO_MIP_THREADS=4 python3 one.py 種 (メモリの上限は ulimit -v で付ける)"""
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(here, "../wrongans_20261112/seed14/fuzz_slack.py")).read().split("\nN = int(sys.argv[1])")[0].replace("os.dup2(fd, 1); os.dup2(fd, 2)", "pass"))
print(ours(gen(int(sys.argv[1]))))
