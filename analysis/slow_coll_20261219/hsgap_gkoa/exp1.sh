W=/home/user/es_slow C=/home/user/es_slow/.miplib_cache
timeout 700 python3 hrun2.py $C/neos-1324574.mps 1 h_1324574_nosym.log mip_detect_symmetry=false >/dev/null 2>&1; echo "h nosym 1324574 $(grep -A3 'Solving report' h_1324574_nosym.log | tr '\n' ' ')"
echo "culgoa r200 $(SEED=1 python3 tsrun2.py $W $C/neos-5051588-culgoa.mps 1 600 tip1_culgoa_r200.err ENOMOTO_T_MIP_CUT_ROUNDS=200)"
