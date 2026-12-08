# P58 (analysis/bigbound_20261207/runp58.cmd の問題) × 1T・4T × 種 1〜3 × def・gh。TL=60 で run_t.py に渡す。
for p in $(tr ' ' '\n' < ../bigbound_20261207/runp58.cmd | cut -d: -f1 | sort -u); do
  for th in 1 4; do for s in 1 2 3; do for tag in def gh; do echo "$p:$th:$s:$tag"; done; done; done
done
