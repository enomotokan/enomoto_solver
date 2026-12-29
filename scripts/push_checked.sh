#!/bin/bash
# push の前に必ず cargo test を通す (親 HEAD5 の指示、2026-12-09。merge の後の cargo test より前の push が 3 回あったため)。
# リポジトリの根から: bash scripts/push_checked.sh <ブランチ> [diff --check で見るパス ...]
# 手順: fetch → (今の HEAD に) merge → (最後に cargo test が通ったコミットから src/・Cargo.* が変わっていれば) cargo test (1 スレッドで全部、4 スレッドで mip::) → diff --check → HEAD を遠隔の <ブランチ> に push。
# cargo test が通らなければ (終了コードが 0 でないか、"test result: ok" がないか、FAILED があれば) push せずに止める。
# 通ったコミットは <git dir>/push_checked_tested に書く (作業木では .git がファイルなので git rev-parse --git-dir で置き場を決める) (コミットしない)。計測を回している間は呼ばないこと (ビルドが走る)。
# 計測中の印 (<git dir>/measuring、置いたプロセスが生きている) があれば、何もせずに止まる。
set -u
cd "$(dirname "$0")/.."
# 計測中の印 (analysis/rel240e_prep_20261214 の run.py が計測の間置く `<git dir>/measuring`) があり、置いたプロセスが生きていれば止める
# (計測中の台では push もビルド (この台本の cargo test) もしない決まりを台本の側でも守る。HEAD5 の依頼 2026-12-14)
M="$(git rev-parse --git-dir)/measuring"
if [ -f "$M" ]; then
  mpid=$(sed -n 's/^pid //p' "$M")
  if [ -n "$mpid" ] && kill -0 "$mpid" 2>/dev/null; then
    echo "push_checked: 計測中 (印 $M、pid $mpid: $(sed -n 's/^what //p' "$M")) なので push もビルドもしない"
    exit 1
  fi
  echo "push_checked: 計測中の印 $M が残っているが pid ${mpid:-?} は終わっている (続ける。印は消す)"
  rm -f "$M"
fi
B=${1:?ブランチ}
shift
git fetch -q origin "$B" || { echo "push_checked: fetch に失敗"; exit 1; }
git merge --no-edit FETCH_HEAD || { echo "push_checked: merge に失敗 (衝突を直してからもう一度)"; exit 1; }
T="$(git rev-parse --git-dir)/push_checked_tested"
last=$(cat "$T" 2>/dev/null || true)
# merge の後の src/・Cargo.* が遠隔の先端と全く同じなら、この push は計測の結果や記録だけ。src は先に push した側がテスト済みなので cargo test を省く
# (計測の台が、ほかの push のたびにテストをやり直して 25 分止まった。HEAD5、2026-12-25)
same_src() { git diff --quiet FETCH_HEAD HEAD -- src Cargo.toml Cargo.lock; }
if same_src; then
  echo "push_checked: src は遠隔の先端と同じ (結果・記録だけの push なので cargo test を省く)"
elif [ -z "$last" ] || ! git cat-file -e "$last^{commit}" 2>/dev/null || ! git diff --quiet "$last" HEAD -- src Cargo.toml Cargo.lock; then
  out=$(mktemp)
  LD_LIBRARY_PATH=/usr/local/lib cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' > "$out" 2>&1
  rc=$?
  grep -E "^test result|FAILED|panicked" "$out" | head -5
  if [ $rc -ne 0 ] || ! grep -q "^test result: ok" "$out" || grep -q "FAILED" "$out"; then
    echo "push_checked: cargo test が通らないので push しない (rc $rc、出力 $out)"
    exit 1
  fi
  # 4 スレッドでも mip のテストを回す (HEAD5 の依頼 2026-12-14: 1 スレッドの cargo test では、4T だけで手伝いのスレッドが休んだまま
  # join で止まる不具合 (PARHOLD の既定化の後、Solver の drop で fj::hold_point を待つ) をすり抜けた)。止まりも捕まえるよう時間の上限を置く
  ENOMOTO_MIP_THREADS=4 LD_LIBRARY_PATH=/usr/local/lib timeout 1800 cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' --lib mip:: > "$out" 2>&1
  rc=$?
  grep -E "^test result|FAILED|panicked" "$out" | head -5 | sed 's/^/4T: /'
  if [ $rc -ne 0 ] || ! grep -q "^test result: ok" "$out" || grep -q "FAILED" "$out"; then
    echo "push_checked: 4 スレッドの cargo test (mip::) が通らないので push しない (rc $rc、124 なら時間切れ = 止まり、出力 $out)"
    exit 1
  fi
  rm -f "$out"
  git rev-parse HEAD > "$T"
else
  echo "push_checked: src は最後に通ったコミット $last から変わっていない (cargo test を省く)"
fi
if [ $# -gt 0 ]; then
  git diff --check FETCH_HEAD HEAD -- "$@" || { echo "push_checked: diff --check で空白の誤り"; exit 1; }
fi
# 手元の HEAD を遠隔の $B に push する (切り離した HEAD で作業している台でも、手元のブランチではなく今の HEAD を送る)。
# 上流の設定 (-u) はブランチの上にいるときだけ
up=""
git symbolic-ref -q HEAD > /dev/null && up="-u"
for i in 1 2 3 4; do
  git push -q $up origin "HEAD:$B" && { git log --oneline -1; exit 0; }
  sleep $((2 ** i))
  # 先に別の push が入って弾かれたとき: 結果・記録だけの push なら、取り込み直してそのまま出し直す (src を変える push は、上のテストからやり直す)
  if same_src; then
    git fetch -q origin "$B" && git merge -q --no-edit FETCH_HEAD || { echo "push_checked: merge に失敗 (衝突を直してからもう一度)"; exit 1; }
    same_src || { echo "push_checked: merge の後の src が遠隔と違う"; exit 1; }
  else
    # src を変える push が、全部のテストの間 (6〜11 分) に入った別の src で弾かれたとき (HEAD5、2026-12-29。同じ台が 5 回続けて弾かれたため):
    # 自分の版は全部のテストを通っているので、取り込んだ版は軽い確かめ (ビルドと 1 スレッドの mip::cuts・presolve) だけで出し、
    # 全部のテストは push の後に回す。落ちたら終了コード 2 で知らせるので、すぐ直すか自分の commit を revert する
    git fetch -q origin "$B" && git merge -q --no-edit FETCH_HEAD || { echo "push_checked: merge に失敗 (衝突を直してからもう一度)"; exit 1; }
    out=$(mktemp)
    CT=(cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]')
    for f in mip::cuts presolve; do
      LD_LIBRARY_PATH=/usr/local/lib "${CT[@]}" --lib $f > "$out" 2>&1 && grep -q "^test result: ok" "$out" && ! grep -q FAILED "$out" || { echo "push_checked: 取り込んだ版の軽い確かめ ($f) が通らないので push しない (出力 $out)"; exit 1; }
    done
    git push -q $up origin "HEAD:$B" || continue
    git log --oneline -1
    echo "push_checked: 取り込んだ版は軽い確かめだけで push した。全部のテストを今から回す"
    LD_LIBRARY_PATH=/usr/local/lib "${CT[@]}" > "$out" 2>&1; rc=$?
    ENOMOTO_MIP_THREADS=4 LD_LIBRARY_PATH=/usr/local/lib timeout 1800 "${CT[@]}" --lib mip:: >> "$out" 2>&1; rc4=$?
    if [ $rc -ne 0 ] || [ $rc4 -ne 0 ] || grep -q FAILED "$out"; then
      echo "push_checked: push の後の全部のテストが通らない (1T $rc・4T $rc4、出力 $out)。すぐ直すか、自分の commit を revert して HEAD5 に知らせること"
      exit 2
    fi
    git rev-parse HEAD > "$T"
    echo "push_checked: push の後の全部のテストも通った"
    rm -f "$out"
    exit 0
  fi
done
echo "push_checked: push に失敗"
exit 1
