cd /home/user/es_bd; export PYTHONPATH=python
go() { n=$1 N=$2 s=$3 T=$4 J=$5; shift 5; echo "## $n: ${T}T $N 件 種 $s から $*"; env "$@" python3 scripts/mip_fuzz_rootbd.py $N $s --threads $T --jobs $J --log /home/user/fz/$n 2>&1 | cut -c1-600; rm -rf /home/user/fz/$n; }
B="ENOMOTO_MIP_ROOTLCG=0"
NI="ENOMOTO_MIP_ROOTLCG=0 ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_MIP_PRECHAIN=0 ENOMOTO_MIP_EARLYHEUR=0 ENOMOTO_MIP_DEBUG_NO_FJ=1"
go nopre1 ${1:-4000} 0 1 4 $B ENOMOTO_MIP_NO_PRESOLVE=1
go noinc1 ${1:-4000} 10000 1 4 $NI
go pre1 ${1:-4000} 20000 1 4 $B
go def1 ${1:-4000} 30000 1 4 ENOMOTO_MIP_SEED_X=0
go nopre4 ${2:-2000} 40000 4 2 $B ENOMOTO_MIP_NO_PRESOLVE=1
go noinc4 ${2:-2000} 50000 4 2 $NI
go nolcgt4 ${2:-2000} 60000 4 2 $B ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_MIP_LCGTHREAD=0
go def4 ${2:-2000} 70000 4 2 ENOMOTO_MIP_SEED_X=0
