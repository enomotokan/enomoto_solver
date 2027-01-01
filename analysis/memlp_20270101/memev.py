"""確保の記録を採る版を作る書き換え (python3 memev.py <作業木>。RUSTFLAGS に -C force-frame-pointers=yes を付けて作る)。
1 MB 以上の確保・解放・伸ばしを、時刻・スレッド・番地・長さ・呼び出し元つきで MEMEV_OUT に 1 行ずつ書く。1 MB 未満は合計だけ数えて各行に添える。
段の印は phase_timing::mark と memguard::trace をそのまま写す。まとめは memrun.py / memsum.py。落ちたときも、そこまでの行が残る。
行: A 時刻 tid 番地 長さ 小さい合計 呼び出し元… / F 時刻 tid 番地 / R 時刻 tid 旧番地 新番地 長さ 小さい合計 呼び出し元… / M 時刻 tid 印"""
import sys
from pathlib import Path
W = Path(sys.argv[1]); f = W / "src/lib.rs"; s = f.read_text()
def r(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a); s = s.replace(a, b)
r("struct SplitAlloc;\n", r'''struct SplitAlloc;
pub(crate) mod memev {
    use std::cell::Cell;
    use std::sync::atomic::{AtomicI32, AtomicI64, AtomicU32, Ordering::Relaxed};
    use std::fmt::Write;
    pub const BIG: usize = 1 << 20;
    const D: usize = 24;
    static FD: AtomicI32 = AtomicI32::new(-2);
    static SMALL: AtomicI64 = AtomicI64::new(0);
    static NT: AtomicU32 = AtomicU32::new(0);
    thread_local! { static TID: Cell<u32> = const { Cell::new(u32::MAX) }; static TOP: Cell<usize> = const { Cell::new(0) }; }
    extern "C" { fn creat(p: *const u8, m: u32) -> i32; fn write(fd: i32, p: *const u8, n: usize) -> isize; fn getenv(p: *const u8) -> *const u8; fn dladdr(a: *const u8, i: *mut [usize; 4]) -> i32; fn clock_gettime(c: i32, t: *mut [i64; 2]) -> i32;
        fn pthread_self() -> usize; fn pthread_getattr_np(t: usize, a: *mut [u64; 8]) -> i32; fn pthread_attr_getstack(a: *const [u64; 8], p: *mut usize, n: *mut usize) -> i32; fn pthread_attr_destroy(a: *mut [u64; 8]) -> i32; }
    // 確保をしない、長さの決まった行の入れ物
    struct L { b: [u8; 900], n: usize }
    impl Write for L { fn write_str(&mut self, s: &str) -> std::fmt::Result { let k = s.len().min(900 - self.n); self.b[self.n..self.n + k].copy_from_slice(&s.as_bytes()[..k]); self.n += k; Ok(()) } }
    fn fd() -> i32 {
        let v = FD.load(Relaxed); if v != -2 { return v; }
        unsafe { let p = getenv(c"MEMEV_OUT".as_ptr() as *const u8); let d = if p.is_null() { -1 } else { creat(p, 0o644) };
            if FD.compare_exchange(-2, d, Relaxed, Relaxed).is_err() { return FD.load(Relaxed); } d }
    }
    fn now() -> f64 { let mut t = [0i64; 2]; unsafe { clock_gettime(1, &mut t); } t[0] as f64 + t[1] as f64 * 1e-9 }
    fn tid() -> u32 { TID.try_with(|t| { if t.get() == u32::MAX { t.set(NT.fetch_add(1, Relaxed)); } t.get() }).unwrap_or(9999) }
    #[inline(always)] pub fn small(d: i64) { SMALL.fetch_add(d, Relaxed); }
    fn out(mut l: L) { let _ = l.write_str("\n"); if l.n == 900 { l.b[899] = b'\n'; } unsafe { write(fd(), l.b.as_ptr(), l.n); } }
    fn stack(l: &mut L) {
        let mut i = [0usize; 4];
        unsafe {
            dladdr(stack as *const u8, &mut i);
            let mut fp: usize; std::arch::asm!("mov {}, rbp", out(reg) fp);
            let top = TOP.try_with(|t| { if t.get() == 0 { let mut a = [0u64; 8]; let (mut b, mut n) = (0usize, 0usize); pthread_getattr_np(pthread_self(), &mut a); pthread_attr_getstack(&a, &mut b, &mut n); pthread_attr_destroy(&mut a); t.set(b + n); } t.get() }).unwrap_or(0);
            for _ in 0..D { if fp & 7 != 0 || fp == 0 || fp + 16 > top { break; } let a = *((fp + 8) as *const usize); let _ = write!(l, " {:x}", a.wrapping_sub(i[1])); let nx = *(fp as *const usize); if nx <= fp { break; } fp = nx; }
        }
    }
    #[inline(never)] pub fn add(p: *mut u8, n: usize) { if fd() < 0 { return; } let mut l = L { b: [0; 900], n: 0 }; let _ = write!(l, "A {:.4} {} {:x} {} {}", now(), tid(), p as usize, n, SMALL.load(Relaxed)); stack(&mut l); out(l) }
    #[inline(never)] pub fn del(p: *mut u8) { if fd() < 0 { return; } let mut l = L { b: [0; 900], n: 0 }; let _ = write!(l, "F {:.4} {} {:x}", now(), tid(), p as usize); out(l) }
    #[inline(never)] pub fn re(o: *mut u8, p: *mut u8, n: usize) { if fd() < 0 { return; } let mut l = L { b: [0; 900], n: 0 }; let _ = write!(l, "R {:.4} {} {:x} {:x} {} {}", now(), tid(), o as usize, p as usize, n, SMALL.load(Relaxed)); stack(&mut l); out(l) }
    pub fn mark(s: &str) { if fd() < 0 { return; } let mut l = L { b: [0; 900], n: 0 }; let _ = write!(l, "M {:.4} {} {}", now(), tid(), s); out(l) }
}
''')
def w(fn):  # alloc / alloc_zeroed
    r(f"            mimalloc::MiMalloc.{fn}(layout)\n        }} else {{\n            std::alloc::System.{fn}(layout)\n        }}",
      f"            memev::small(layout.size() as i64);\n            mimalloc::MiMalloc.{fn}(layout)\n        }} else {{\n            let p = std::alloc::System.{fn}(layout);\n            if layout.size() >= memev::BIG {{ memev::add(p, layout.size()) }} else {{ memev::small(layout.size() as i64) }}\n            p\n        }}")
w("alloc"); w("alloc_zeroed")
r("    unsafe fn dealloc(&self, ptr: *mut u8, layout: std::alloc::Layout) {\n", "    unsafe fn dealloc(&self, ptr: *mut u8, layout: std::alloc::Layout) {\n        if layout.size() >= memev::BIG { memev::del(ptr) } else { memev::small(-(layout.size() as i64)) }\n")
r("            return mimalloc::MiMalloc.realloc(ptr, layout, new_size);", "            memev::small(new_size as i64 - layout.size() as i64);\n            return mimalloc::MiMalloc.realloc(ptr, layout, new_size);")
r("            return std::alloc::System.realloc(ptr, layout, new_size);", """            let (a, b) = (layout.size() >= memev::BIG, new_size >= memev::BIG);
            let p = std::alloc::System.realloc(ptr, layout, new_size);
            match (a, b) { (true, true) => memev::re(ptr, p, new_size), (false, true) => { memev::small(-(layout.size() as i64)); memev::add(p, new_size) }, (true, false) => { memev::del(ptr); memev::small(new_size as i64) }, _ => memev::small(new_size as i64 - layout.size() as i64) }
            return p;""")
f.write_text(s)
def h(fn, a, b):
    q = W / fn; t = q.read_text(); assert t.count(a) == 1, (fn, t.count(a)); q.write_text(t.replace(a, b))
h("src/phase_timing.rs", "pub fn mark(name: &'static str) {\n", "pub fn mark(name: &'static str) {\n    crate::memev::mark(name);\n")
h("src/memguard.rs", "pub fn trace(tag: &str) {\n", "pub fn trace(tag: &str) {\n    crate::memev::mark(tag);\n")
