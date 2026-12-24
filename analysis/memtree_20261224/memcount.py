"""確保の数えの版を作るための書き換え (src/lib.rs と src/fixhash.rs に当てる。python3 memcount.py [作業木] で当て、測ったら git checkout で 2 つとも戻す)。
終わりに標準エラーへ MEMCOUNT <確保の回数> <うち 4KB 以上> <バイト> <うち 4KB 以上> <0 埋めの確保のバイト> <再確保の回数> <再確保の後のバイト>
<SipHash の計算の回数 (FixHash の表の引き・挿入)> <u64 の速いハッシュの回数> を出す。"""
import sys
from pathlib import Path
WT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
f = WT / "src/lib.rs"; s = f.read_text()
def r(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a); s = s.replace(a, b)
r("struct SplitAlloc;\n", """struct SplitAlloc;
pub(crate) static MC: [std::sync::atomic::AtomicU64; 9] = [const { std::sync::atomic::AtomicU64::new(0) }; 9];
extern "C" { fn atexit(f: extern "C" fn()) -> i32; }
extern "C" fn mc_print() { let v: Vec<u64> = MC.iter().map(|x| x.load(std::sync::atomic::Ordering::Relaxed)).collect(); eprintln!("MEMCOUNT {v:?}"); }
#[inline]
fn mc(n: usize, zero: bool) {
    use std::sync::atomic::Ordering::Relaxed;
    if MC[0].fetch_add(1, Relaxed) == 0 { unsafe { atexit(mc_print); } }
    MC[2].fetch_add(n as u64, Relaxed);
    if n >= 4096 { MC[1].fetch_add(1, Relaxed); MC[3].fetch_add(n as u64, Relaxed); }
    if zero { MC[4].fetch_add(n as u64, Relaxed); }
}
""")
r("    unsafe fn alloc(&self, layout: std::alloc::Layout) -> *mut u8 {\n", "    unsafe fn alloc(&self, layout: std::alloc::Layout) -> *mut u8 {\n        mc(layout.size(), false);\n")
r("    unsafe fn alloc_zeroed(&self, layout: std::alloc::Layout) -> *mut u8 {\n", "    unsafe fn alloc_zeroed(&self, layout: std::alloc::Layout) -> *mut u8 {\n        mc(layout.size(), true);\n")
r("        let old_small = layout.size() < MIMALLOC_SIZE_LIMIT;\n", "        MC[5].fetch_add(1, std::sync::atomic::Ordering::Relaxed);\n        MC[6].fetch_add(new_size as u64, std::sync::atomic::Ordering::Relaxed);\n        let old_small = layout.size() < MIMALLOC_SIZE_LIMIT;\n")
f.write_text(s)
f = WT / "src/fixhash.rs"; s = f.read_text()
r("    fn build_hasher(&self) -> DefaultHasher {\n", "    fn build_hasher(&self) -> DefaultHasher {\n        crate::MC[7].fetch_add(1, std::sync::atomic::Ordering::Relaxed);\n")
if "for MixU64Hasher" in s:
    r("        let mut z = self.0.wrapping_add(", "        crate::MC[8].fetch_add(1, std::sync::atomic::Ordering::Relaxed);\n        let mut z = self.0.wrapping_add(")
f.write_text(s)
