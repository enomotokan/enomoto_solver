//! 番号 → `u32` の並びの表。ほとんどの番号が空の表 (列 × 側ごとの見張り・含意など) のためのもの。
//!
//! `Vec<Vec<u32>>` は空の番号にも 24 バイトを使う。列が 140 万の問題 (uc720-7-4-4-8) では 1 つの表が 67 MB になり、LCG の探索役は
//! 1 本でそれを 4 つ持つので、4 スレッドで 1 GB を越えた (analysis/memtree_20261224/README.md)。ここでは番号ごとに 4 バイトの見出しだけを置き、
//! 並びは中身が入った番号の分だけ持つ。見出しも、最初に何か入るまで確保しない。
//! 並びの中の順は `Vec<Vec<u32>>` と同じ (後ろに足し、抜くのは [`ListMap::list_mut`] を通して呼ぶ側が行う)。

#[derive(Clone, Default)]
pub(crate) struct ListMap {
    /// 番号の数
    nkeys: usize,
    /// 番号ごとの、並びの番号 + 1 (0 は空)。何も入っていなければ長さ 0
    head: Vec<u32>,
    lists: Vec<Vec<u32>>,
}

impl ListMap {
    pub(crate) fn new(nkeys: usize) -> Self {
        ListMap { nkeys, head: Vec::new(), lists: Vec::new() }
    }

    /// 番号の数を `nkeys` に増やす (少なければ何もしない)
    pub(crate) fn grow(&mut self, nkeys: usize) {
        if nkeys > self.nkeys {
            self.nkeys = nkeys;
            if !self.head.is_empty() {
                self.head.resize(nkeys, 0);
            }
        }
    }

    /// 番号 `k` の並びの番号 ([`Self::list`]・[`Self::list_mut`] に渡す)。一度付いたら変わらない
    #[inline]
    pub(crate) fn slot(&self, k: usize) -> Option<usize> {
        match self.head.get(k) {
            Some(&h) if h != 0 => Some(h as usize - 1),
            _ => None,
        }
    }

    #[inline]
    pub(crate) fn list(&self, slot: usize) -> &[u32] {
        &self.lists[slot]
    }

    #[inline]
    pub(crate) fn list_mut(&mut self, slot: usize) -> &mut Vec<u32> {
        &mut self.lists[slot]
    }

    /// 番号 `k` の並び (なければ空)
    #[inline]
    pub(crate) fn get(&self, k: usize) -> &[u32] {
        self.slot(k).map_or(&[], |s| &self.lists[s])
    }

    #[inline]
    pub(crate) fn push(&mut self, k: usize, v: u32) {
        if self.head.is_empty() {
            self.head = vec![0; self.nkeys];
        }
        let h = self.head[k];
        if h != 0 {
            self.lists[h as usize - 1].push(v);
        } else {
            self.lists.push(vec![v]);
            self.head[k] = self.lists.len() as u32;
        }
    }

    /// 使っているバイト数 (診断用)
    pub(crate) fn bytes(&self) -> usize {
        self.head.capacity() * 4 + self.lists.capacity() * 24 + self.lists.iter().map(|v| v.capacity() * 4).sum::<usize>()
    }
}

#[cfg(test)]
mod tests {
    use super::ListMap;

    /// 乱数の足し・抜きで `Vec<Vec<u32>>` と同じ中身・同じ順になること
    #[test]
    fn same_as_vec_of_vec() {
        let mut r = 0x9E37_79B9_7F4A_7C15u64;
        let mut next = move || {
            r ^= r << 13;
            r ^= r >> 7;
            r ^= r << 17;
            r
        };
        let (mut a, mut b) = (ListMap::new(20), vec![Vec::<u32>::new(); 20]);
        assert!(a.get(3).is_empty() && a.get(100).is_empty());
        for step in 0..5000u32 {
            if step == 2500 {
                a.grow(31);
                b.resize(31, Vec::new());
            }
            let k = (next() % b.len() as u64) as usize;
            if next() % 5 < 3 {
                a.push(k, step);
                b[k].push(step);
            } else if !b[k].is_empty() {
                let i = (next() % b[k].len() as u64) as usize;
                let s = a.slot(k).unwrap();
                assert_eq!(a.list_mut(s).swap_remove(i), b[k].swap_remove(i));
            }
            assert_eq!(a.get(k), b[k].as_slice());
        }
        for (k, v) in b.iter().enumerate() {
            assert_eq!(a.get(k), v.as_slice());
        }
    }
}
