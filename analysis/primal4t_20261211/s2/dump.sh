S=/tmp/claude-0/-home-user-enomoto-solver/2958d286-7684-596b-ba47-dea5ade0c837/scratchpad; mkdir -p $S/dump
until [ "$(grep -c peak $S/s2mem.out 2>/dev/null)" -ge 3 ]; do sleep 30; done
cd /home/user/es_rel240c
for p in nexp-150-20-8-5 momentum1; do
  LOGDIR=$S/dump timeout 400 python analysis/primal4t_20261211/s2/logrun.py $p def 3 200 ENOMOTO_MIP_SUBMIP_DUMP=$S/dump/${p}_ 2>&1 | head -3
  grep -h "sub-MIP dump\|parallel sub-MIP started\|parallel sub-MIP (" $S/dump/${p}_def_s3_*.log | head -30
done
