# 試作 STRUCTCUT (k と q) と BIGMCYC=ce を合わせた fuzz (本当の 1T・4T)。結果は fuzz_sc.out
cd /home/user/wt_sc
V=$(git rev-parse --short=9 HEAD)
for th in 1 4; do
  echo "== STRUCTCUT=kq BIGMCYC=ce t$th mip_fuzz_bigm.py 500 (版 $V)"
  ENOMOTO_MIP_STRUCTCUT=kq ENOMOTO_MIP_BIGMCYC=ce ENOMOTO_MIP_THREADS=$th python3 scripts/mip_fuzz_bigm.py 500 2>/dev/null | tail -1
  echo "== STRUCTCUT=kq BIGMCYC=ce t$th mip_fuzz_vs_highs.py 500"
  ENOMOTO_MIP_STRUCTCUT=kq ENOMOTO_MIP_BIGMCYC=ce ENOMOTO_MIP_THREADS=$th python3 scripts/mip_fuzz_vs_highs.py 500 2>/dev/null | tail -1
  echo "== STRUCTCUT=kq BIGMCYC=ce t$th mip_fuzz_fixed_charge.py 300"
  ENOMOTO_MIP_STRUCTCUT=kq ENOMOTO_MIP_BIGMCYC=ce ENOMOTO_MIP_THREADS=$th python3 scripts/mip_fuzz_fixed_charge.py 300 2>/dev/null | tail -1
  echo "== STRUCTCUT=k t$th mip_fuzz_bigm.py 500"
  ENOMOTO_MIP_STRUCTCUT=k ENOMOTO_MIP_THREADS=$th python3 scripts/mip_fuzz_bigm.py 500 2>/dev/null | tail -1
done
