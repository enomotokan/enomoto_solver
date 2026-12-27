//! 求解の番号と、求解ごとに分けた控え (analysis/crosssolve_20261227)。
//!
//! 一番外の求解 ([`crate::mip::solve_mip`]) の始めに番号を振り ([`enter`])、その求解のスレッドに持たせる。[`PerSolve`] に置いた値は番号ごとに分かれるので、
//! 次の求解にも、同じプロセスで並んで走る別の求解にも渡らない。サブ MIP は番号を振らないので、親の求解の値をそのまま使う。
//!
//! 番号のないスレッド (番号を写していない手伝いのスレッド) は、走っている求解が 1 つならその求解のものとみなす。2 つ以上なら控えを使わない
//! (どの求解のものか決められないので、ほかの求解の値を読み書きしない)。
use std::cell::Cell;
use std::sync::Mutex;
use std::sync::atomic::{AtomicU64, Ordering};

static NEXT: AtomicU64 = AtomicU64::new(1);
/// 走っている一番外の求解の番号
static ACTIVE: Mutex<Vec<u64>> = Mutex::new(Vec::new());

thread_local! {
    /// このスレッドが働いている求解の番号 (0 = 分からない)
    static OWN: Cell<u64> = const { Cell::new(0) };
}

pub(crate) fn active() -> std::sync::MutexGuard<'static, Vec<u64>> {
    ACTIVE.lock().unwrap_or_else(|e| e.into_inner())
}

/// 求解の終わりに番号を片付ける見張り ([`enter`])
pub(crate) struct Guard {
    id: u64,
    prev: u64,
}

/// 一番外の求解の始め: 新しい番号を振り、このスレッドと、この求解のために作った rayon のプールのスレッドに持たせる
pub(crate) fn enter() -> Guard {
    let id = NEXT.fetch_add(1, Ordering::Relaxed);
    active().push(id);
    let prev = OWN.with(|c| c.replace(id));
    if rayon::current_thread_index().is_some() {
        rayon::broadcast(|_| OWN.with(|c| c.set(id)));
    }
    Guard { id, prev }
}

impl Drop for Guard {
    fn drop(&mut self) {
        OWN.with(|c| c.set(self.prev));
        active().retain(|&i| i != self.id);
    }
}

/// このスレッドの番号 (0 = 分からない)。別のスレッドへ写すのに使う
pub(crate) fn own() -> u64 {
    OWN.with(|c| c.get())
}

/// 番号 `id` をこのスレッドに置いて `f` を実行し、元に戻す
pub(crate) fn with<R>(id: u64, f: impl FnOnce() -> R) -> R {
    let prev = OWN.with(|c| c.replace(id));
    let r = f();
    OWN.with(|c| c.set(prev));
    r
}

/// 番号 `id` をこのスレッドに置いたままにする
pub(crate) fn install(id: u64) {
    OWN.with(|c| c.set(id));
}

/// このスレッドが働いている求解の番号 (分からなければ `None`)
pub(crate) fn current() -> Option<u64> {
    match own() {
        0 => {
            let a = active();
            if a.len() == 1 { Some(a[0]) } else { None }
        }
        id => Some(id),
    }
}

/// 求解ごとに分けた控え
pub(crate) struct PerSolve<T>(Mutex<Vec<(u64, T)>>);

impl<T: Copy> PerSolve<T> {
    pub(crate) const fn new() -> Self {
        PerSolve(Mutex::new(Vec::new()))
    }

    /// この求解の値 (まだなければ `None`)
    pub(crate) fn get(&self) -> Option<T> {
        let id = current()?;
        self.0.lock().unwrap_or_else(|e| e.into_inner()).iter().find(|e| e.0 == id).map(|e| e.1)
    }

    /// この求解の値を `f(今の値)` に置き換えて返す。どの求解か分からなければ、置かずに `f(None)` を返す
    pub(crate) fn update(&self, f: impl FnOnce(Option<T>) -> T) -> T {
        let Some(id) = current() else { return f(None) };
        let mut g = self.0.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(e) = g.iter_mut().find(|e| e.0 == id) {
            e.1 = f(Some(e.1));
            return e.1;
        }
        // 初めて置くときに、終わった求解の値を捨てる
        let live = active().clone();
        g.retain(|e| live.contains(&e.0));
        let v = f(None);
        g.push((id, v));
        v
    }
}

/// 求解ごとに分けた錠: `Mutex`・`RwLock` の静的変数の代わりに置く (口は同じ)。中身は求解ごとに `init` から始まる。
/// どの求解のものか分からないスレッド (走っている求解が 2 つ以上のとき) は、番号 0 の欄を使う (ほかの求解の中身は見えない)
pub(crate) struct Slots<T: 'static> {
    init: fn() -> T,
    v: Mutex<Vec<(u64, T)>>,
}

/// [`Slots`] の錠 (この求解の欄を指す)
pub(crate) struct SlotGuard<T: 'static> {
    g: std::sync::MutexGuard<'static, Vec<(u64, T)>>,
    i: usize,
}

impl<T> std::ops::Deref for SlotGuard<T> {
    type Target = T;
    fn deref(&self) -> &T {
        &self.g[self.i].1
    }
}

impl<T> std::ops::DerefMut for SlotGuard<T> {
    fn deref_mut(&mut self) -> &mut T {
        &mut self.g[self.i].1
    }
}

impl<T> Slots<T> {
    pub(crate) const fn new(init: fn() -> T) -> Self {
        Slots { init, v: Mutex::new(Vec::new()) }
    }

    /// この求解の欄の錠を取る (なければ作る。作るときに、終わった求解の欄を捨てる)
    pub(crate) fn lock(&'static self) -> std::sync::LockResult<SlotGuard<T>> {
        let id = current().unwrap_or(0);
        let mut g = self.v.lock().unwrap_or_else(|e| e.into_inner());
        let i = g.iter().position(|e| e.0 == id).unwrap_or_else(|| {
            let live = active().clone();
            g.retain(|e| live.contains(&e.0));
            g.push((id, (self.init)()));
            g.len() - 1
        });
        Ok(SlotGuard { g, i })
    }

    /// [`Self::lock`] と同じ (`RwLock` の読む口)
    pub(crate) fn read(&'static self) -> std::sync::LockResult<SlotGuard<T>> {
        self.lock()
    }

    /// [`Self::lock`] と同じ (`RwLock` の書く口)
    pub(crate) fn write(&'static self) -> std::sync::LockResult<SlotGuard<T>> {
        self.lock()
    }
}

/// 求解ごとに分けた値: `AtomicBool`・`AtomicUsize` などの静的変数の代わりに置く (口は同じ。順序の引数は使わない)
pub(crate) struct Val<T: Copy + 'static>(Slots<T>);

impl<T: Copy> Val<T> {
    pub(crate) const fn new(init: fn() -> T) -> Self {
        Val(Slots::new(init))
    }

    pub(crate) fn load(&'static self, _: Ordering) -> T {
        *self.0.lock().unwrap_or_else(|e| e.into_inner())
    }

    pub(crate) fn store(&'static self, v: T, _: Ordering) {
        *self.0.lock().unwrap_or_else(|e| e.into_inner()) = v;
    }

    pub(crate) fn swap(&'static self, v: T, _: Ordering) -> T {
        std::mem::replace(&mut *self.0.lock().unwrap_or_else(|e| e.into_inner()), v)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 次の求解にも、並んで走る別の求解にも値が渡らず、入れ子 (番号を振らない) では親の値が残る
    #[test]
    fn values_are_separate_per_solve() {
        static V: PerSolve<usize> = PerSolve::new();
        let first = |d: usize| V.update(|v| v.unwrap_or(d));
        let a = enter();
        assert_eq!((first(1), first(2)), (1, 1));
        // 並んで走る別の求解が始まり、終わる
        std::thread::spawn(move || {
            let _b = enter();
            assert_eq!(V.get(), None);
            assert_eq!((V.update(|v| v.unwrap_or(3)), V.update(|v| v.unwrap_or(4))), (3, 3));
        })
        .join()
        .unwrap();
        assert_eq!(first(5), 1);
        // 番号を写した手伝いのスレッドは親の値を使う
        let id = own();
        std::thread::spawn(move || assert_eq!(with(id, || V.get()), Some(1))).join().unwrap();
        // 錠の形も同じ
        static L: Slots<Vec<usize>> = Slots::new(Vec::new);
        L.lock().unwrap().push(7);
        std::thread::spawn(move || {
            let _b = enter();
            assert!(L.read().unwrap().is_empty());
            L.write().unwrap().clear();
        })
        .join()
        .unwrap();
        assert_eq!(L.lock().unwrap()[..], [7]);
        drop(a);
        let _c = enter();
        assert!(L.lock().unwrap().is_empty());
        assert_eq!(V.get(), None);
        assert_eq!(first(6), 6);
    }
}
