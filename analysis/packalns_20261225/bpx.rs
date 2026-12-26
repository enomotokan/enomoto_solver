// 箱詰めの真の値を求める専用の全探索 (rustc -O bpx.rs。入力: 容量 秒の上限 大きさ…)。使い方は bpx.py
// 箱詰めの判定: K 箱に入るか。箱を 1 つずつ、残りの最大の品目を必ず入れて「極大な詰め方」で埋める。無駄の合計が K*C - 合計を超えたら戻る。失敗した残り集合を覚える。
use std::collections::HashSet;use std::io::*;
struct S{w:Vec<i64>,c:i64,seen:HashSet<(u64,i64)>,n:u64,t:std::time::Instant,lim:f64,out:Vec<u64>,stop:bool}
impl S{
fn go(&mut self,rem:u64,k:i64,waste:i64)->bool{ // waste = 残せる無駄
 if rem==0{return true} if k==0||self.stop{return false}
 self.n+=1; if self.n&4095==0&&self.t.elapsed().as_secs_f64()>self.lim{self.stop=true;return false}
 if self.seen.contains(&(rem,k)){return false}
 let f=rem.trailing_zeros() as usize;let r=rem&!(1u64<<f);
 let ok=self.fill(r,f+1,1u64<<f,self.c-self.w[f],rem,k,waste);
 if !ok&&!self.stop&&self.seen.len()<60_000_000{self.seen.insert((rem,k));} ok}
// i 以降の品目から足す
fn fill(&mut self,r:u64,i:usize,b:u64,gap:i64,rem:u64,k:i64,waste:i64)->bool{
 if self.stop{return false}
 let m=if i>=64{0}else{r>>i<<i};
 // 入る次の品目
 let mut q=m;while q!=0{let j=q.trailing_zeros() as usize;if self.w[j]<=gap{break}q&=q-1;}
 if q==0{ // これ以上足せない: 飛ばした品目が入る (極大でない) なら捨てる
  if gap>waste{return false}
  let mut t=rem&!b;while t!=0{let j=t.trailing_zeros() as usize;if self.w[j]<=gap{return false}t&=t-1;}
  self.out.push(b); if self.go(rem&!b,k-1,waste-gap){return true} self.out.pop();return false}
 let j=q.trailing_zeros() as usize;
 // 残りの品目を全部足しても無駄が大きすぎるなら切る
 let mut s=0;let mut t=q;while t!=0{let x=t.trailing_zeros() as usize;s+=self.w[x];if s>=gap{break}t&=t-1;} if gap-s>waste{return false}
 if self.fill(r&!(1<<j),j+1,b|1<<j,gap-self.w[j],rem,k,waste){return true}
 self.fill(r,j+1,b,gap,rem,k,waste)}
}
fn main(){let mut s=String::new();stdin().read_to_string(&mut s).unwrap();let v:Vec<i64>=s.split_whitespace().map(|x|x.parse().unwrap()).collect();let(c,lim)=(v[0],v[1] as f64);let mut w=v[2..].to_vec();w.sort();w.reverse();
let tot:i64=w.iter().sum();let mut k=(tot+c-1)/c;loop{let ws=k*c-tot;let mut x=S{w:w.clone(),c,seen:HashSet::new(),n:0,t:std::time::Instant::now(),lim,out:vec![],stop:false};let ok=x.go(if w.len()==64{!0}else{(1u64<<w.len())-1},k,ws);
let v=ok&&{let mut a=0u64;let mut g=x.out.len() as i64<=k;for &b in &x.out{g&=a&b==0;a|=b;let z:i64=(0..w.len()).filter(|&i|b>>i&1==1).map(|i|w[i]).sum();g&=z<=c}g&&a.count_ones() as usize==w.len()};
println!("K={} {} 節点 {} {:.1}s",k,if x.stop{"時間切れ"}else if ok{if v{"入る (検算済み)"}else{"検算に失敗"}}else{"入らない"},x.n,x.t.elapsed().as_secs_f64());if ok||x.stop{break}k+=1;}}
