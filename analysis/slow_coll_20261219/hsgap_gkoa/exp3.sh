W=/home/user/es_slow C=/home/user/es_slow/.miplib_cache
echo "1324574 dd0_orb8k $(SEED=1 python3 tsrun2.py $W $C/neos-1324574.mps 1 600 tip1_1324574_dd0_orb8k.err ENOMOTO_MIP_DEPDROP=0 ENOMOTO_T_MIP_SYM_OF_SCHREIER_ORBIT=8192)"
echo "1324574 dd0_nosch $(SEED=1 python3 tsrun2.py $W $C/neos-1324574.mps 1 600 tip1_1324574_dd0_nosch.err ENOMOTO_MIP_DEPDROP=0 ENOMOTO_MIP_NO_SYM_OF_SCHREIER=1)"
timeout 700 python3 hrun2.py $C/neos-5051588-culgoa.mps 1 h_culgoa_noheur.log mip_heuristic_effort=0.0 >/dev/null 2>&1; echo h_culgoa_noheur done
