# supportcase18 1T に packdp の腕 (ENOMOTO_MIP_ALNS_ARMS=p) を足した走
while pgrep -f scratchpad/s18.sh >/dev/null; do sleep 2; done
O=/home/user/enomoto_solver/analysis/sc18_20261225/logs; cd /tmp
for s in 1 2 3; do ENOMOTO_MIP_ALNS_ARMS=p ENOMOTO_MIP_LOG=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=/home/user/es_bis/python ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=$s python3 /home/user/es_bis/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/supportcase18.mps --time-limit 300 --threads 1 > $O/t1p_s$s.log 2>&1; echo "t1 ARMS=p s$s $(tail -1 $O/t1p_s$s.log | grep -oE '"(status|objective|bound|nodes|time)": [^,]*' | tr '\n' ' ')"; grep "new incumbent" $O/t1p_s$s.log | tail -3|cut -c1-150; grep "packdp" $O/t1p_s$s.log | cut -c1-200 | head -4; done
