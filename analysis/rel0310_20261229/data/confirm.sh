# 0.3.9 (lib39) と候補 (libA) で、直しの元になった例を解く。bash confirm.sh 作業の置き場 ["版 ..."] (4 つまで同時)
export S=$1 PATH=$1/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 R=/home/user/enomoto_solver; O=$S/ex; mkdir -p $O; cd /
run() { # 版 名前 秒 台本 引数...
  local v=$1 n=$2 t=$3; shift 3; PYTHONPATH=$S/$v/python timeout $t python3 "$@" > $O/$v.$n.txt 2>/dev/null </dev/null; echo "$v $n rc=$? $(tail -1 $O/$v.$n.txt | cut -c1-160)"; }
export -f run; export O
K=$R/analysis/widecoef_20261224/release039/data/k8.py; B=$R/tests/data/lp_bugs
for v in ${2:-lib39 libA}; do
  for t in 1 4; do for f in tinycost_mip_87 tinycost_mip_2409 wideint_mip_6044061; do echo $v ${f}_${t}T 60 $K $B/$f.txt $t; done; done
  echo $v hang10035_4T_tl5 40 $R/analysis/hang10035/repro.py 4 5
  echo $v hang10035_1T 40 $R/analysis/hang10035/repro.py 1
  echo $v snpshort_1T 100 $R/analysis/snpbound_20261229/shortfuzz.py 25 1
done | xargs -P 2 -L1 bash -c 'run "$@"' _ | sort
