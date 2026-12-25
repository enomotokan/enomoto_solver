cd /home/user/enomoto_solver/analysis/bp59_20261225
for s in 2 8 10 5 7 1; do bash loop.sh give_cns 4 $s ENOMOTO_MIP_LCGGIVE=cns; done
for s in 2 8 10 5; do bash loop.sh give_n 4 $s ENOMOTO_MIP_LCGGIVE=n; done
echo G1_DONE
