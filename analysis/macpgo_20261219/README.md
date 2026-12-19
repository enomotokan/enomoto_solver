# macOS の wheel 作りで PGO の計測用の版が落ちる件 (2026-12-19)

## 何が起きたか

- 0.3.0 の release.yml (run 50460932046、job 155700125250) の macOS x86_64 (macos-15-intel) で、
  build_dist_wheel.sh の「== train base」(pgo_train.py) が計測用の版 (-Cprofile-generate) で SIGSEGV (exit 139) になった。
- 0.2.0 のとき (11-27) に macOS aarch64 で同じ落ち方をし、aarch64 は pgo: "0" で PGO を外してあった。

## 原因

作業ブランチで workflow_dispatch の一時の診断を回して確かめた (c7c902525a、run 50469067431・50474319686)。

1. スタック溢れではない。そのまま・RUST_MIN_STACK=256MiB・4T のどれも 0.3 秒ほどで落ちた。
2. lldb のバックトレース (run 50474319686):
   - 落ちたのは rayon の作業スレッド 'enomoto-0' (EXC_BAD_ACCESS、address=0x20008d)。
   - 呼び出しの順は
     `rayon WorkerThread::from → mi_theap_malloc_zero_aligned_at_overalloc → _mi_malloc_generic → mi_thread_init
      → _mi_meta_zalloc → mi_bbitmap_try_find_and_clear_generic → __llvm_profile_instrument_target+67`。
   - 主スレッドは in_worker_cold で待っていた (最初の solve の始め)。
3. mimalloc の C のコード (libmimalloc-sys 0.1.49) が計測つきで組まれていた。
   - cc クレート 1.4.7 は既定で inherit_rustflags が真。CARGO_ENCODED_RUSTFLAGS の -Cprofile-generate・-Cprofile-use を、
     C のコンパイラが clang (ToolFamily::Clang) なら -fprofile-generate=・-fprofile-use= として C に付ける (src/flags.rs)。
   - macOS では Apple の clang が mimalloc を計測つきで組み、その計測が rustc の LLVM の計測の実行時 (profiler_builtins) と
     版が合わず、値の計測 (__llvm_profile_instrument_target) の記録で壊れたアドレスを読んで落ちる。
   - Linux (gcc)・Windows (MSVC) では cc が引き継がないので起きない。

x86-64 の macOS だけの未定義動作でもなく、Rust のコードの不具合でもない。作りの組み合わせの問題。

## 直し (17ff9c24d)

scripts/build_dist_wheel.sh で、macOS のときだけ CFLAGS に `-fno-profile-generate -fno-profile-use` を足す。
環境の CFLAGS は cc の引き継いだフラグより後に並ぶので打ち消せる。

- 手元の clang 18 で確かめた: `-fprofile-generate=… -fno-profile-generate` で計測の記号が 0 (打ち消さないと 3)、
  `-fprofile-use=/nonexist -fno-profile-use` は読み込みに行かない (打ち消さないとエラー)。
- 変わるのは「macOS の wheel で mimalloc の C に PGO が掛からない」ことだけ。
  Rust のコード・Linux と Windows の wheel は変わらず、求解の道筋も変わらない (アロケータの C の最適化の差だけ)。

## 確かめ

- run 50477181957 (head a0c0e95d6、一時の release.yml で dispatch のときだけ macOS を、aarch64 も PGO ありで回した):
  - macOS x86_64: train base 109 秒・train v3 105 秒が通り、PGO の wheel (_core.abi3.so と _core_v3.abi3.so、18.3 MB) ができた。
  - macOS aarch64 (PGO あり): train base 78 秒が通り、wheel (8.6 MB) ができた。
- Linux の作りは変わらないので、Linux の check_default・fuzz・cargo test は回し直していない
  (src は変えていない。直前の Linux の確かめは analysis/mzzv42z_inc_20261219 のときで、すべて合格)。
- 一時の release.yml の変更は戻した。aarch64 は今も pgo: "0" のまま (PGO に戻すかは別に決める)。
