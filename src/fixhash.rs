//! 回す順が走りごとに変わらない HashMap・HashSet (analysis/det1tfg_20261222 の 8 節、親 HEAD5 の依頼。既存の `ENOMOTO_MIP_DETHASH` (一部の走査を鍵の順に並べる) とは別)。
//!
//! std の `HashMap::new()` は、鍵のハッシュの種をプロセスごと (表ごと) に乱数で決める (`RandomState`)。そのため同じ入力・同じ設定でも、
//! 表を回す順が走りごとに変わり、1 スレッドでも道筋が分かれていた (30n20b8 1T 種 2 の行の列挙の締め、同 6 節)。
//! ここの型は種を固定した SipHash (`DefaultHasher::new()`、std の `RandomState` と同じハッシュ関数) を使うので、同じ挿入の並びなら同じ順に回る。
//! 外から来る入力の衝突攻撃への備えは、このソルバーでは要らない (親 HEAD5 の判断)。
//!
//! `ENOMOTO_MIP_FIXHASH=0` (または `off`) で、前と同じく種をプロセスごとの乱数にする (比べ用。表ごとでなくプロセスごとの 1 つの種)。
//! 作り方は `HashMap::default()`・`HashMap::with_capacity_and_hasher(n, Default::default())` (std の `new`・`with_capacity` は `RandomState` 専用)。

use std::collections::hash_map::{DefaultHasher, RandomState};
use std::hash::BuildHasher;

/// 種を固定した (既定) か、プロセスごとの乱数にした (`ENOMOTO_MIP_FIXHASH=0`) SipHash を作る
#[derive(Clone, Copy, Default, Debug)]
pub struct DetState;

fn random_state() -> Option<&'static RandomState> {
    static R: std::sync::OnceLock<Option<RandomState>> = std::sync::OnceLock::new();
    R.get_or_init(|| matches!(std::env::var("ENOMOTO_MIP_FIXHASH").as_deref(), Ok("0") | Ok("off")).then(RandomState::new)).as_ref()
}

impl BuildHasher for DetState {
    type Hasher = DefaultHasher;
    #[inline]
    fn build_hasher(&self) -> DefaultHasher {
        match random_state() {
            None => DefaultHasher::new(),
            Some(r) => r.build_hasher(),
        }
    }
}

pub type HashMap<K, V> = std::collections::HashMap<K, V, DetState>;
pub type HashSet<T> = std::collections::HashSet<T, DetState>;
