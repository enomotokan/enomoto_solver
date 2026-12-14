#!/bin/bash
# push の前に必ず cargo test を通す (親 HEAD5 の指示、2026-12-09。merge の後の cargo test より前の push が 3 回あったため)。
# リポジトリの根から: bash scripts/push_checked.sh <ブランチ> [diff --check で見るパス ...]
# 手順: fetch → (今の HEAD に) merge → (最後に cargo test が通ったコミットから src/・Cargo.* が変わっていれば) cargo test (1 スレッドで全部、4 スレッドで mip::) → diff --check → HEAD を遠隔の <ブランチ> に push。
# cargo test が通らなければ (終了コードが 0 でないか、"test result: ok" がないか、FAILED があれば) push せずに止める。
# 通ったコミットは .git/push_checked_tested に書く (コミットしない)。計測を回している間は呼ばないこと (ビルドが走る)。
set -u
cd "$(dirname "$0")/.."
B=${1:?ブランチ}
shift
git fetch -q origin "$B" || { echo "push_checked: fetch に失敗"; exit 1; }
git merge --no-edit FETCH_HEAD || { echo "push_checked: merge に失敗 (衝突を直してからもう一度)"; exit 1; }
last=$(cat .git/push_checked_tested 2>/dev/null || true)
if [ -z "$last" ] || ! git cat-file -e "$last^{commit}" 2>/dev/null || ! git diff --quiet "$last" HEAD -- src Cargo.toml Cargo.lock; then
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
  git rev-parse HEAD > .git/push_checked_tested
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
done
echo "push_checked: push に失敗"
exit 1
