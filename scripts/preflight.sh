#!/bin/bash
# 計測の前の確かめ (HEAD5 の依頼 2026-12-14、analysis/rel240e_prep_20261214)。リポジトリの根から: bash scripts/preflight.sh [前の版の作業木 ...]
# 確かめるもの (どれかが外れたら最後に「preflight: NG」と出して終了コード 1。全部通れば「preflight: OK」で 0):
#   1. git の版と、作業木がきれいか (src・python・Cargo.*・pyproject.toml に未コミットの変更がないか。分析の置き場の未追跡は見ない)
#   2. 読み込むソルバー (import enomoto_solver) の道がこの作業木の python/ で、その .so がこの作業木の target/release の今のビルドと同じか
#   3. highspy が 1.16.1 か (pip show と import の両方)
#   4. ディスクの空き (このリポジトリの置き場)
#   5. 台の表示: CPU のモデル名と MHz (lscpu)、nproc、メモリ、ホスト名
#   6. 走っているほかの計測・ビルドがないか (run_miplib_benchmark の worker、cargo・rustc、計測中の印 .git/measuring)
#   7. drop_caches を使っていないか (計測で動く台本に drop_caches への書き込みがないこと。2026-12-14 に禁止。scripts/ のほかの台本の書き込みは注で出す)
# 引数に前の版の作業木を渡すと、その作業木の版と、python/enomoto_solver の .so があるかも見る (前の版を並べる腕のため)。
# drop_caches は呼ばない (この台本も読むだけ)。
set -u
cd "$(dirname "$0")/.."
WT=$(pwd)
ng=0
bad() { echo "  NG: $*"; ng=1; }
ok() { echo "  ok: $*"; }
echo "== 1. git の版・作業木"
echo "  作業木 $WT"
echo "  版 $(git rev-parse HEAD) ($(git log -1 --format='%cd' --date=iso))"
if git diff --quiet HEAD -- src python Cargo.toml Cargo.lock pyproject.toml && [ -z "$(git ls-files --others --exclude-standard -- src python)" ]; then
  ok "src・python・Cargo.*・pyproject.toml に未コミットの変更なし"
else
  bad "src・python・Cargo.*・pyproject.toml に未コミットの変更がある: $(git status --short -- src python Cargo.toml Cargo.lock pyproject.toml | head -5 | tr '\n' ' ')"
fi
echo "== 2. 読み込むソルバー"
PYOUT=$(cd / && python3 -c "import enomoto_solver, importlib.metadata as m, os; print(os.path.realpath(enomoto_solver.__file__)); print(m.version('enomoto-solver'))" 2>&1)
SOLPATH=$(echo "$PYOUT" | sed -n 1p)
echo "  import enomoto_solver -> $SOLPATH (版 $(echo "$PYOUT" | sed -n 2p))"
case "$SOLPATH" in
  "$WT"/python/enomoto_solver/*) ok "この作業木の python/ を読む" ;;
  *) bad "この作業木の python/ を読んでいない (site-packages の古い写しや別の作業木の可能性。pip install -e . をやり直す)" ;;
esac
SO=$(ls "$WT"/python/enomoto_solver/_core*.so 2>/dev/null | head -1)
LIB="$WT/target/release/lib_core.so"
if [ -n "$SO" ] && [ -f "$LIB" ]; then
  if cmp -s "$SO" "$LIB"; then ok ".so ($SO) は target/release/lib_core.so と同じ"; else bad ".so ($SO) が target/release/lib_core.so と違う (pip install -e . をやり直す)"; fi
  if [ -n "$(find src -newer "$LIB" -name '*.rs' | head -1)" ]; then bad "src に lib_core.so より新しいファイルがある (cargo build --release をやり直す): $(find src -newer "$LIB" -name '*.rs' | head -3 | tr '\n' ' ')"; else ok "lib_core.so は src より新しい"; fi
else
  bad "python/enomoto_solver の .so か target/release/lib_core.so がない"
fi
for P in "$@"; do
  echo "  前の版の作業木 $P: 版 $(git -C "$P" rev-parse HEAD 2>/dev/null || echo '?')"
  if ls "$P"/python/enomoto_solver/_core*.so > /dev/null 2>&1; then ok "前の版の .so あり"; else bad "前の版の作業木 $P に python/enomoto_solver/_core*.so がない (その作業木で cargo build --release と .so の写しを済ませる)"; fi
  git -C "$P" diff --quiet HEAD -- src python Cargo.toml Cargo.lock pyproject.toml 2>/dev/null || bad "前の版の作業木 $P に未コミットの変更がある"
done
echo "== 3. highspy"
HV_PIP=$(pip show highspy 2>/dev/null | sed -n 's/^Version: //p')
HV_IMP=$(cd / && python3 -c "import highspy; h = highspy.Highs(); print(h.version())" 2>/dev/null)
echo "  pip show highspy: ${HV_PIP:-なし}、import した版: ${HV_IMP:-なし} (PYTHONPATH=${PYTHONPATH:-})"
[ "$HV_IMP" = "1.16.1" ] && ok "import する highspy は 1.16.1" || bad "import する highspy が 1.16.1 でない (PYTHONPATH に 1.16.1 の置き場を足すか pip install highspy==1.16.1)"
[ "$HV_PIP" = "1.16.1" ] || echo "  注: pip show の版 ($HV_PIP) は import する版と違う。PYTHONPATH で 1.16.1 を読ませているなら構わない"
echo "== 4. ディスクの空き"
df -h "$WT" | tail -1 | awk '{print "  " $0}'
AV=$(df -Pk "$WT" | tail -1 | awk '{print $4}')
[ "$AV" -gt $((5 * 1024 * 1024)) ] && ok "空き 5 GB 以上" || bad "空きが 5 GB 未満 ($((AV / 1024)) MB)。ログと .miplib_cache の分が足りない恐れ"
echo "== 5. 台の表示"
echo "  ホスト名 $(hostname)"
lscpu 2>/dev/null | grep -E "^(Model name|CPU MHz|CPU max MHz|CPU\(s\)|Thread\(s\) per core|Core\(s\) per socket|Socket\(s\))" | sed 's/^/  /'
grep -m1 "cpu MHz" /proc/cpuinfo | sed 's/^/  \/proc\/cpuinfo: /'
echo "  nproc $(nproc)"
free -g | sed -n 2p | awk '{print "  メモリ " $2 " GB (使用 " $3 " GB、空き " $7 " GB)"}'
echo "== 6. ほかの計測・ビルド"
OTHER=$(ps -eo pid,etime,args | grep -E "run_miplib_benchmark|--worker-(ours|highs|scip)|cargo (build|test)|rustc " | grep -v grep)
if [ -z "$OTHER" ]; then ok "走っている計測・ビルドなし"; else bad "走っている計測・ビルドがある:"; echo "$OTHER" | head -5 | sed 's/^/    /'; fi
if [ -f .git/measuring ]; then
  pid=$(sed -n 's/^pid //p' .git/measuring)
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then bad "計測中の印 .git/measuring がある (pid $pid は生きている): $(head -3 .git/measuring | tr '\n' ' ')"
  else echo "  注: 計測中の印 .git/measuring が残っているが、pid ${pid:-?} は終わっている (消してよい: rm .git/measuring)"; fi
else
  ok "計測中の印なし"
fi
echo "== 7. drop_caches"
# 計測で動く台本 (run_miplib_benchmark.py と rel240e の台本) に drop_caches への書き込みがあれば NG。scripts/ のほかの台本の書き込みは注として出す
# (scripts/auto_bench/mitt_full.py は WSL の台の古い計測台本で drop_caches を呼ぶ。240 問の計測では使わない)
dc_hits() { grep -lE "(echo|tee|sysctl).*drop_caches|drop_caches.*(write|open)" "$@" 2>/dev/null | grep -v "scripts/preflight.sh"; }
HITS=$(dc_hits scripts/run_miplib_benchmark.py analysis/rel240e_prep_20261214/*.py analysis/rel240e_prep_20261214/*.sh)
if [ -z "$HITS" ]; then ok "計測で動く台本に drop_caches への書き込みなし"; else bad "計測で動く台本に drop_caches への書き込みがある (2026-12-14 に禁止): $HITS"; fi
OTHERS=$(dc_hits $(find scripts -name "*.py" -o -name "*.sh"))
[ -n "$OTHERS" ] && echo "  注: 計測では使わない台本に drop_caches への書き込みがある (使わないこと): $(echo $OTHERS)"
echo
if [ $ng -eq 0 ]; then echo "preflight: OK"; exit 0; else echo "preflight: NG"; exit 1; fi
