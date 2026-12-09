# 7 節: P58 と lcgproof の 19 問 (analysis/lcgclq_20261209/args.sh と同じ 69 問) × 1T × 種 1 × 印 ${TAGS_RUN:-def cq cm gb}。TL は run_t.py に渡す (時間は 60、診断は 20)。
for p in $( (tr ' ' '\n' < ../bigbound_20261207/runp58.cmd | cut -d: -f1; python3 -c "import json;[print(x['problem']) for x in json.load(open('../lcgproof_20261207/picked.json'))['picked']]") | sort -u); do
  for tag in ${TAGS_RUN:-def cq cm gb}; do echo "$p:1:1:$tag"; done
done
