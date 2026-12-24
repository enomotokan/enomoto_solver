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

/// `u64` の鍵 1 つだけを持つ集合 ([`U64Set`]) 用のハッシャ。SipHash の代わりに splitmix64 の仕上げ (掛け算とずらしの混ぜ) を 1 回かける。
/// 種はないので、同じ挿入の並びなら同じ表になり、回す順も走りごとに変わらない (決定的)。挿入と問い合わせだけに使う所向け
/// (LCG のプロービングの含意の組の重複の印 `impl_seen`: doon の前処理の 26% が SipHash の計算だった、analysis/dynparam_20261223/tickleak.md)
#[derive(Clone, Copy, Default, Debug)]
pub struct MixU64Hasher(u64);

impl std::hash::Hasher for MixU64Hasher {
    #[inline]
    fn finish(&self) -> u64 {
        let mut z = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }
    #[inline]
    fn write_u64(&mut self, x: u64) {
        self.0 = x;
    }
    fn write(&mut self, bytes: &[u8]) {
        // `u64` 以外の鍵は想定しない (念のため 8 バイトずつ混ぜる)
        for c in bytes.chunks(8) {
            let mut b = [0u8; 8];
            b[..c.len()].copy_from_slice(c);
            self.0 = self.0.rotate_left(29) ^ u64::from_le_bytes(b);
        }
    }
}

/// [`MixU64Hasher`] を使う `u64` の集合 (挿入と問い合わせ用。種を持たず決定的)
pub type U64Set = std::collections::HashSet<u64, std::hash::BuildHasherDefault<MixU64Hasher>>;

/// [`MixU64Hasher`] を使う `u64` の鍵の表 (種を持たず決定的)。回す順は [`HashMap`] (SipHash) と違うので、
/// 回した順が答えに効く所では使わない (使う所で順をそろえる。analysis/dynparam_20261223/prebreak.md)
pub type U64Map<V> = std::collections::HashMap<u64, V, std::hash::BuildHasherDefault<MixU64Hasher>>;
