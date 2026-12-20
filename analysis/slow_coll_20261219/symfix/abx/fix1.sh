W=/home/user/enomoto_solver C=/home/user/enomoto_solver/.miplib_cache
for th in 1 4; do
for v in "def:X=1" "A:ENOMOTO_MIP_DEPDROP=sa" "B:ENOMOTO_MIP_SYM_OF_ORBIT_AUTO=1" "AB:ENOMOTO_MIP_DEPDROP=sa ENOMOTO_MIP_SYM_OF_ORBIT_AUTO=1"; do
 n=${v%%:*}; e=${v#*:}
 [ $n = def ] && [ $th = 1 ] && continue
 echo "1324574 t$th $n $(SEED=1 python3 tsrun3.py $W $C/neos-1324574.mps $th 600 fix_${n}_t$th.err $e)"
done; done
