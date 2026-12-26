cd /home/user/enomoto_solver; p=$1; k=$2; [ $k = 1 ] || export ENOMOTO_MIP_ROOTLP_PERTURB=$k
ENOMOTO_DEBUG_RACE=1 python3 analysis/comp07_20261225/onerun.py $p 1 1 300 2>/tmp/claude-0/s/749437105810/scratchpad/m_${p}_$k.log > /tmp/claude-0/s/749437105810/scratchpad/m_${p}_$k.out
