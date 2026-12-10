# 根の周ごとの下界 (1T、def と ce)。ソルバーは 1 つずつ。
cd /home/user/wt_g1
OUT=/tmp/claude-0/-home-user-enomoto-solver/eb9d8c05-7e50-5ea8-96e7-a8b30cc8cced/scratchpad/rr
for ps in "lectsched-5-obj 1" "neos-3046615-murg 1" "neos-1456979 1" "neos-5107597-kakapo 1" "timtab1 1" "ic97_potential 1" "supportcase33 1" "glass4 1"; do
  set -- $ps; p=$1; s=$2
  mps=/home/user/enomoto_solver/.miplib_cache/$p.mps
  [ -f $mps ] || mps=/home/user/wt_g1/.miplib_cache/$p.mps
  for arm in def ce; do
    f=$OUT/${p}_${arm}_s$s.err
    [ -s $f ] && grep -q "^MIP: BIGMCYC\|status" $f && continue
    if [ $arm = ce ]; then B=ce; else B=; fi
    env ENOMOTO_MIP_BIGMCYC=$B ENOMOTO_MIP_CUTSTOP_LOG=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=$s \
      timeout 400 python3 scripts/run_miplib_benchmark.py --worker-ours $mps --time-limit 300 --threads 1 > $OUT/${p}_${arm}_s$s.out 2> $f
    echo "$p $arm $s $(tail -c 300 $OUT/${p}_${arm}_s$s.out | tr '\n' ' ' | cut -c1-200)"
  done
done
