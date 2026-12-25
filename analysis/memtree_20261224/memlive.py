"""生きている確保の内訳を採る版を作るための書き換え (src/lib.rs に当てる。python3 memlive.py [作業木] で当て、測ったら git checkout で戻す)。
32KB 以上の確保は全部、それより小さいものは 64KB 分ごとに 1 つを代表に取り (重み = その間のバイト)、フレームポインタの鎖で呼び出し元を記す。
生きている量が前の写しより 3% 増えるたびに写しを取り直し、終わりに MEMLIVE_OUT へ最大のときの写しを書く: 1 行 = バイト スレッド 番地 (モジュールの始めからの差) ...
注意: 数えるのは確保した長さで、触っていない予約も入る (行列積の作業場はスレッドごとに L3 の 2 倍を予約する。README 5.19 節)。頭の rss と比べること。
RUSTFLAGS="-C force-frame-pointers=yes" で作ること。まとめは livesum.py。"""
import sys
from pathlib import Path
WT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
f = WT / "src/lib.rs"; s = f.read_text()
def r(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a); s = s.replace(a, b)
r("struct SplitAlloc;\n", r'''struct SplitAlloc;
mod memlive {
    use std::cell::Cell;
    use std::sync::atomic::{AtomicU32, AtomicU64, AtomicUsize, Ordering::Relaxed};
    const D: usize = 14;
    #[derive(Clone, Copy)]
    struct Rec { w: usize, tid: u32, ip: [usize; D] }
    type M = std::collections::HashMap<usize, Rec>;
    static T: std::sync::Mutex<Option<M>> = std::sync::Mutex::new(None);
    static SNAP: std::sync::Mutex<Vec<Rec>> = std::sync::Mutex::new(Vec::new());
    static LIVE: AtomicUsize = AtomicUsize::new(0);
    static PEAK: AtomicUsize = AtomicUsize::new(0);
    static NT: AtomicU32 = AtomicU32::new(0);
    static RSS: AtomicU64 = AtomicU64::new(0);
    // 記した番地かの粗いふるい (数。0 なら表を引かない)
    static F: [AtomicU32; 1 << 18] = [const { AtomicU32::new(0) }; 1 << 18];
    thread_local! { static IN: Cell<bool> = const { Cell::new(false) }; static ACC: Cell<usize> = const { Cell::new(0) }; static TID: Cell<u32> = const { Cell::new(u32::MAX) };
        static TOP: Cell<usize> = const { Cell::new(0) }; }
    extern "C" { fn atexit(f: extern "C" fn()) -> i32; fn dladdr(a: *const u8, i: *mut [usize; 4]) -> i32;
        fn pthread_self() -> usize; fn pthread_getattr_np(t: usize, a: *mut [u64; 8]) -> i32; fn pthread_attr_getstack(a: *const [u64; 8], p: *mut usize, n: *mut usize) -> i32; fn pthread_attr_destroy(a: *mut [u64; 8]) -> i32; }
    #[inline] fn slot(p: usize) -> &'static AtomicU32 { &F[(p >> 4).wrapping_mul(0x9E37_79B9_7F4A_7C15) >> 46] }
    #[inline]
    pub fn add(p: *mut u8, n: usize) {
        if p.is_null() { return; }
        let w = if n >= 32768 { n } else {
            let Ok(a) = ACC.try_with(|a| { let v = a.get() + n; a.set(if v >= 65536 { 0 } else { v }); v }) else { return };
            if a < 65536 { return; }
            a
        };
        rec(p as usize, w);
    }
    #[inline(never)]
    fn rec(p: usize, w: usize) {
        if IN.try_with(|i| i.replace(true)).unwrap_or(true) { return; }
        let mut ip = [0usize; D];
        unsafe {
            let mut fp: usize;
            std::arch::asm!("mov {}, rbp", out(reg) fp);
            let top = TOP.with(|t| { if t.get() == 0 { let mut a = [0u64; 8]; let (mut b, mut n) = (0usize, 0usize); pthread_getattr_np(pthread_self(), &mut a); pthread_attr_getstack(&a, &mut b, &mut n); pthread_attr_destroy(&mut a); t.set(b + n); } t.get() });
            for x in ip.iter_mut() {
                if fp & 7 != 0 || fp == 0 || fp + 16 > top { break; }
                *x = *((fp + 8) as *const usize);
                let nx = *(fp as *const usize);
                if nx <= fp { break; }
                fp = nx;
            }
        }
        let tid = TID.with(|t| { if t.get() == u32::MAX { t.set(NT.fetch_add(1, Relaxed)); } t.get() });
        let mut g = T.lock().unwrap();
        if g.is_none() { *g = Some(M::new()); unsafe { atexit(dump); } }
        let m = g.as_mut().unwrap();
        slot(p).fetch_add(1, Relaxed);
        if let Some(o) = m.insert(p, Rec { w, tid, ip }) { slot(p).fetch_sub(1, Relaxed); LIVE.fetch_sub(o.w, Relaxed); }
        let l = LIVE.fetch_add(w, Relaxed) + w;
        if l as f64 > 1.03 * PEAK.load(Relaxed) as f64 {
            PEAK.store(l, Relaxed);
            *SNAP.lock().unwrap() = m.values().copied().collect();
            let rss = std::fs::read_to_string("/proc/self/statm").ok().and_then(|t| t.split(' ').nth(1).and_then(|v| v.parse::<u64>().ok())).unwrap_or(0) * 4096;
            RSS.store(rss, Relaxed);
        }
        drop(g);
        IN.with(|i| i.set(false));
    }
    #[inline]
    pub fn del(p: *mut u8) {
        let p = p as usize;
        if slot(p).load(Relaxed) == 0 { return; }
        if IN.try_with(|i| i.replace(true)).unwrap_or(true) { return; }
        if let Some(m) = T.lock().unwrap().as_mut() { if let Some(o) = m.remove(&p) { slot(p).fetch_sub(1, Relaxed); LIVE.fetch_sub(o.w, Relaxed); } }
        IN.with(|i| i.set(false));
    }
    extern "C" fn dump() {
        IN.with(|i| i.set(true));
        let Ok(path) = std::env::var("MEMLIVE_OUT") else { return };
        let mut i = [0usize; 4];
        unsafe { dladdr(dump as *const u8, &mut i); }
        let mut o = format!("# peak {} rss {}\n", PEAK.load(Relaxed), RSS.load(Relaxed));
        for r in SNAP.lock().unwrap().iter() {
            o += &format!("{} {}", r.w, r.tid);
            for a in r.ip { if a != 0 { o += &format!(" {:x}", a.wrapping_sub(i[1])); } }
            o.push('\n');
        }
        let _ = std::fs::write(path, o);
    }
}
''')
r("""        if layout.size() < MIMALLOC_SIZE_LIMIT {
            mimalloc::MiMalloc.alloc(layout)
        } else {
            std::alloc::System.alloc(layout)
        }
""", """        let p = if layout.size() < MIMALLOC_SIZE_LIMIT { mimalloc::MiMalloc.alloc(layout) } else { std::alloc::System.alloc(layout) };
        memlive::add(p, layout.size());
        p
""")
r("""        if layout.size() < MIMALLOC_SIZE_LIMIT {
            mimalloc::MiMalloc.alloc_zeroed(layout)
        } else {
            std::alloc::System.alloc_zeroed(layout)
        }
""", """        let p = if layout.size() < MIMALLOC_SIZE_LIMIT { mimalloc::MiMalloc.alloc_zeroed(layout) } else { std::alloc::System.alloc_zeroed(layout) };
        memlive::add(p, layout.size());
        p
""")
r("        if layout.size() < MIMALLOC_SIZE_LIMIT {\n            mimalloc::MiMalloc.dealloc(ptr, layout)", "        memlive::del(ptr);\n        if layout.size() < MIMALLOC_SIZE_LIMIT {\n            mimalloc::MiMalloc.dealloc(ptr, layout)")
r("        if old_small && new_small {\n            return mimalloc::MiMalloc.realloc(ptr, layout, new_size);\n        }\n        if !old_small && !new_small {\n            return std::alloc::System.realloc(ptr, layout, new_size);\n        }\n",
  "        if old_small == new_small {\n            memlive::del(ptr);\n            let p = if old_small { mimalloc::MiMalloc.realloc(ptr, layout, new_size) } else { std::alloc::System.realloc(ptr, layout, new_size) };\n            memlive::add(p, new_size);\n            return p;\n        }\n")
f.write_text(s)
