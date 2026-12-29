# 同じ種の塊を版ごとに解く (塊ごとに再開できる)。bash fz.sh 作業の置き場 種類 版 [同時の数]
# 種類: w1 (big-M --wide 1T 7 万種) n1 (--wide なし 1T 1.7 万種) w4 (wide 4T 6000 種) wi1・wi4 (wideint) tc (小さい費用) wf (small・wide の fuzz 1T・4T)
#       lf (大きい係数の固定列の LP: 1T 0〜3999・30000〜33999、4T 20000〜23999) bd (公約数の大きい行、1T・4T 各 5000)
#       lp (LP の fuzz) sn (snapfuzz) fo (forcefuzz) u1・u4・un (利用者型 1T 5 万・4T 2 万・上限なし 1T 5 万)
export S=$1 K=$2 V=$3 R=/home/user/enomoto_solver PATH=$1/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; J=${4:-4}; export O=$S/fz/$K.$V; mkdir -p $O
export PYTHONPATH=$S/$V/python D9=$R/analysis/widecoef_20261224/release039/data
one() { # 名前 秒の上限 スレッド 台本 引数...
  local n=$1 t=$2 th=$3; shift 3; [ -s $O/$n.txt ] && grep -q "^rc=0" $O/$n.txt && return
  ENOMOTO_MIP_THREADS=$th timeout $t python3 "$@" 2>/dev/null </dev/null | grep -a "^bad\|^BAD\|^loose\|^結果\|^{\|^seed\|^誤り\|^問題\|^OUT" > $O/$n.tmp; echo "rc=${PIPESTATUS[0]}" >> $O/$n.tmp; mv $O/$n.tmp $O/$n.txt; }
export -f one; cd /
SW=$R/analysis/control30_20261228/fuzz_switch.py
case $K in
 w1) for a in $(seq 50000 250 119750); do echo $a 1500 1 $SW 250 $a --wide; done;;
 n1) for a in $(seq 5000 250 21750); do echo $a 1500 1 $SW 250 $a; done;;
 w4) for a in $(seq 60000 250 65750); do echo $a 1500 4 $SW 250 $a --wide; done; J=1;;
 wi1) for a in $(seq 0 500 9500) $(seq 2000000 500 2004500) $(seq 3000000 500 3014500); do echo $a 120 1 $R/scripts/mip_fuzz_wideint.py 500 $a; done;;
 wi4) for a in $(seq 1000000 250 1009750); do echo $a 120 4 $R/scripts/mip_fuzz_wideint.py 250 $a; done; J=2;;
 tc) for a in $(seq 0 100 2900); do echo $a 600 1 $R/analysis/kumeu_cut_20261228/tinycost.py $a $((a+100)); done;;
 wf) for a in 9310000 9311000 9340000 9341000; do for b in 0 250 500 750; do for k in small wide; do for t in 1 4; do echo ${k}_${t}_$((a+b)) 1500 $t $R/analysis/midfuzz_20261225/wfz.py $k $((a+b)) 250 $t; done; done; done; done;;
 lf) for a in $(seq 0 1000 3000) $(seq 30000 1000 33000); do echo 1_$a 300 1 $R/analysis/widecoef_20261224/lpfold_20261229/lpfuzz.py 1000 $a 1; done; for a in $(seq 20000 1000 23000); do echo 4_$a 300 4 $R/analysis/widecoef_20261224/lpfold_20261229/lpfuzz.py 1000 $a 4; done;;
 bd) for t in 1 4; do for a in $(seq 0 500 4500); do echo ${t}_$a 300 $t $R/analysis/rel0310_20261229/data/bigdiv_all.py $a $((a+500)) $t; done; done;;
 lp) for a in $(seq 0 1000 19000); do echo w$a 120 1 $R/scripts/lp_fuzz_wide.py 1000 $a lp; done;;
 sn) for t in 1 4; do for a in $(seq 100000 1000 107000); do echo ${t}_$a 600 $t $D9/snapfuzz.py 1000 $a $t; done; done;;
 fo) for a in $(seq 0 500 5500); do echo 1_$a 900 1 $D9/forcefuzz.py 500 $a 1; done; for a in $(seq 0 500 3500); do echo 4_$a 900 4 $D9/forcefuzz.py 500 $a 4; done;;
esac | xargs -P $J -L1 bash -c 'one "$@"' _
echo "$K $V 塊 $(ls $O/*.txt | wc -l) rc≠0: $(grep -L '^rc=0' $O/*.txt | xargs -r -n1 basename | tr '\n' ' ')"
