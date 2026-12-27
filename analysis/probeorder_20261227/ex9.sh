# ex9 の ×1 と並べ替え 1〜4: 順の札 (0・h・hu・hut) × 列挙の順 (bm = 既定、bma = 探りの後)。bash ex9.sh <版の置き場>
for p in ex9 ex9__q1 ex9__q2 ex9__q3 ex9__q4; do for e in bm bma; do for a in 0 h hu hut; do
python3 run.py $1 $p 1 1 120 ours ${a}_$e ENOMOTO_MIP_PRBORD=$a ENOMOTO_MIP_PRBENUM=$e; done; done; done
