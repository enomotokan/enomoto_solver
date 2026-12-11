# 試作 ROOTPAR2=w の fuzz (本当の 4T、比べ先 highspy 1.16.1)。結果は fuzz_w.out
cd /home/user/wt_ps
V=$(git rev-parse --short=9 HEAD)
export OPENBLAS_NUM_THREADS=1
for s in mip_fuzz_vs_highs.py:1000 mip_fuzz_bigm.py:500 mip_fuzz_fixed_charge.py:500 mip_fuzz_mcf.py:300 mip_fuzz_clique.py:300; do
  f=${s%%:*}; n=${s##*:}
  echo "== ROOTPAR2=w t4 $f $n (版 $V)"
  ENOMOTO_MIP_ROOTPAR2=w ENOMOTO_MIP_THREADS=4 python3 scripts/$f $n 2>&1 | grep -E "^HIGHSPY|^bad|REFBAD|WRONG|mismatch" | tail -4
done
