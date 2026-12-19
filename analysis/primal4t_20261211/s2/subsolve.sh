S=/tmp/claude-0/-home-user-enomoto-solver/2958d286-7684-596b-ba47-dea5ade0c837/scratchpad
while kill -0 1013 2>/dev/null; do sleep 15; done
cd /home/user/es_rel240c
for f in nexp-150-20-8-5_4 nexp-150-20-8-5_2 momentum1_3 momentum1_4; do for arm in v021 def; do
  if [ $arm = v021 ]; then py=.v021env/bin/python; else py=python; fi
  out=$(env -u PYTHONPATH ENOMOTO_MIP_THREADS=1 OPENBLAS_NUM_THREADS=1 timeout 300 $py scripts/run_miplib_benchmark.py --worker-ours $S/dump/$f.mps --time-limit 120 --threads 1 2>/dev/null | grep '^{' | tail -1)
  echo "$f $arm $out" | cut -c1-330
done; done
