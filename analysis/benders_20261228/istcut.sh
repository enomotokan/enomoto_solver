# istanbul-no-cutoff: 根のカット後の LP で、元の LP と分解を比べる (並べ替え 2 通り)
set -e; P=istanbul-no-cutoff; C=/home/user/bdcut; export OPENBLAS_NUM_THREADS=1
M=$(cd ../..; pwd); [ -f $C/${P}_cut.mps ] || { SRC=$(PYTHONPATH=$M/scripts python3 -c "import run_miplib_benchmark as r, pathlib; print(r.fetch('$P', pathlib.Path('$M/.miplib_cache')))" | tail -1); echo "$SRC"
python3 lpcut.py "$SRC" $C 300; }
python3 keepcut.py /home/user/bdpre/$P.mps.gz $C/${P}_cut.mps $C/${P}_cutloc.mps
# またぐカットは 0 本。書き出した LP には目的値の定数 600 が入っていないので、最適値 204.08170701 から 600 を引いて渡す
for q in 1 2; do for a in cut:full cut:1 cut:3 cut:0; do BD_PERM=$q python3 bnb.py $C/${P}_${a%%:*}.mps ${a##*:} -395.91829299 60 /home/user/bdpre/$P.mps.gz | python3 -c "
import sys,json; r=json.loads(sys.stdin.read()); r['lpkind']='$a'; r['perm']=$q; print(json.dumps(r))" | tee -a res_ist_cut.jsonl | cut -c1-420; done; done
