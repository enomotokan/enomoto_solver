# con38.sh: 返す点が許容の幅を越えて破る種の数え (0.3.7 = libq、差分 = lib38、差分 + POLISH_FEAS = lib39)。1T 8000 種、4T 2000 種
S=/tmp/claude-0/s/690987479085/scratchpad; cd /; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1
f(){ PYTHONPATH=$S/$1/python ENOMOTO_MIP_THREADS=$2 timeout 1500 python3 $S/bf/conscan.py $3 $(($3+200)) 2>/dev/null | grep -aE '^BADPT|^SCAN' > $S/bf/con38/$1_$2_$3.txt; }; export -f f; export S; mkdir -p $S/bf/con38
for v in libq lib38 lib39; do (seq 0 200 3999; seq 9060000 200 9063999) | xargs -P 4 -I{} bash -c "f $v 1 {}"; done
for v in libq lib38 lib39; do (seq 0 200 999; seq 9063000 200 9063999) | xargs -P 1 -I{} bash -c "f $v 4 {}"; done; echo end
