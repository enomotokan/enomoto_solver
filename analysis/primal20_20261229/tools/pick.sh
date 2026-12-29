# 走の切れ目で比べを止め、診断を回して再開する
cd /home/user/p20; export OPENBLAS_NUM_THREADS=1; S=$(sed -n 's/^pid //p' /home/user/enomoto_solver/.git/measuring)
kill -STOP $S; while pgrep -f "log2.py" >/dev/null; do sleep 0.5; done
for p in sing326 50v-10 leo2 brazil3 nexp-150-20-8-5 neos-3216931-puriri proteindesign122trx11p8; do ls logs/e5_${p}_*.x | sed 's#logs/##;s#\.x$##' | xargs timeout 700 /home/user/venv_h/bin/python3 pick.py $p > pk_$p.log 2>&1 & [ $(jobs -r | wc -l) -ge 4 ] && wait -n; done; wait
kill -CONT $S; date -u; tail -n 2 hs.out
