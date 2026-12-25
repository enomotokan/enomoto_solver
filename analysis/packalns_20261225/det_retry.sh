# det_*.txt の「行なし」だけを、行が読めるまで (最大 12 回) 回し直す: PKG の置き場は PYTHONPATH。bash det_retry.sh <PACKCNT の値> <MPS の置き場> <det_*.txt>
for p in $(grep 行なし $3 | cut -d' ' -f1); do for i in $(seq 12); do
  r=$(ENOMOTO_MIP_PACKCNT=$1 ENOMOTO_MIP_BINPACK_DETECT_ONLY=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=1 timeout 200 python3 /home/user/enomoto_solver/scripts/run_miplib_benchmark.py --worker-ours $2/$p.mps --time-limit 60 --threads 1 2>&1 | grep -a -m1 "BINPACK_DETECT: .*s)")
  [ -n "$r" ] && { sed -i "s|^$p 行なし|$p $r|" $3; break; }; done; done
