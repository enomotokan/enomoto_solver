"""turia の開始解で、目的に関わらない連続の列 (元の列 1〜200) を 0 にする (前処理が 0 に固定するので、値が残ると開始解が捨てられる)。python3 zeroslack.py 入 出"""
import sys
L = open(sys.argv[1]).read().split()
for j in range(1, 201): L[j] = "0.0"
open(sys.argv[2], "w").write("\n".join(L))
