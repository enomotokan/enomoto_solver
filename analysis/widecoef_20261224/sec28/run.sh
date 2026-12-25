S=/tmp/claude-0/s/690987479085/scratchpad; cd $S/bf; export PATH=$S/venv/bin:$PATH PYTHONPATH=$S/libbf/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_PACKALNS=0
( for A in $(seq 0 1000 11000); do for v in 0 1; do echo "ENOMOTO_T_PATH_BASE_AMAX_FREE=$v python3 $S/fa/cnt.py 1000 $A > d_${v}_$A.txt 2>&1"; done; done
  for A in 0 1000 2000 3000; do for v in 0 1; do echo "ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_T_PATH_BASE_AMAX_FREE=$v python3 $S/fa/cnt.py 1000 $A > n_${v}_$A.txt 2>&1"; done; done
  for A in 0 1000; do for v in 0 1; do echo "WIDE_EQ=all ENOMOTO_T_PATH_BASE_AMAX_FREE=$v python3 $S/fa/cnt.py 1000 $A > e_${v}_$A.txt 2>&1"; done; done
  for v in 0 1; do echo "ENOMOTO_T_PATH_BASE_AMAX_FREE=$v python3 /home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py 1500 > s_$v.txt 2>&1"; done
) | xargs -d '\n' -P 3 -I{} bash -c '{}'
echo fuzz 済み; date
python3 p58bf.py p58bf.jsonl 60 3; echo P58 済み; date
