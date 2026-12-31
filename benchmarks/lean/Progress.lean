import Problema.Progress

open Problema
namespace ProgressExample
open Progress

-- A decision before the continuation is known.
open Direction
def prices : Prices 2 1 := fun a i =>
  if a.val = 2 then 4 else if a.val = i.val then 1 else 20

def tests : Fin 3 → Test 1 Bool
  | 0 => ⟨fun _ => false,0⟩
  | 1 => ⟨fun i => i == 1,1⟩
  | _ => ⟨fun i => i == 1,4⟩

def old (i : Fin 2) := if i.val = 0 then 9 else 12
def new (i : Fin 2) := if i.val = 0 then 6 else 7
def exactly (u : Nat) : Costs := (· = u)

theorem minimum (u) : Distance (exactly u) u :=
  distance_iff.mpr ⟨rfl,fun ⟨_,e,lt⟩ => (Nat.ne_of_lt lt) e⟩

theorem bounds (rest : Fin 2 → Costs)
    (possible : ∃ n, Via (fun i => exactly (old i)) rest n) :
    ∃ x y, Distance (Via (fun i => exactly (old i)) rest) x ∧
      Distance (Via (fun i => exactly (new i)) rest) y ∧
      3 ≤ (x : Int) - y ∧ (x : Int) - y ≤ 5 := by
  have a := fun i => minimum (old i)
  have b := fun i => minimum (new i)
  obtain ⟨x,y,hx,hy,_⟩ := ((guarantee_iff a b).mpr (Int.le_refl _) rest).realized possible
  exact ⟨x,y,hx,hy,interval a b hx hy⟩

-- One checked submission per case, plus its private proof cost. The
-- second method submits one case and pays one more to transfer it to all.
def separate (xs : List Nat) (work : Nat → Costs) : Costs := fun n =>
  ∃ pay : Nat → Nat, (∀ i ∈ xs, work i (pay i)) ∧ n = xs.length + (xs.map pay).sum

def single (xs : List Nat) (work : Nat → Costs) : Costs := fun n =>
  ∃ i ∈ xs, ∃ k, work i k ∧ n = k + 2

private theorem affordable (xs : List Nat) (pay : Nat → Nat) (ne : xs ≠ []) :
    ∃ i ∈ xs, xs.length * pay i ≤ (xs.map pay).sum := by
  obtain ⟨i,hi,eq⟩ := List.mem_map.mp (List.min_mem (show xs.map pay ≠ [] by simp [ne]))
  have bound (ys : List Nat) (sub : ∀ j ∈ ys, j ∈ xs) :
      ys.length * pay i ≤ (ys.map pay).sum := by
    induction ys with
    | nil => simp
    | cons j ys ih =>
      have le : pay i ≤ pay j := by
        rw [eq]
        exact List.min_le_of_mem (List.mem_map.mpr ⟨j,sub j (by simp),rfl⟩)
      have := ih fun k hk => sub k (List.mem_cons_of_mem _ hk)
      simp only [List.length_cons,Nat.succ_mul,List.map_cons,List.sum_cons]
      omega
  exact ⟨i,hi,bound xs fun _ h => h⟩

theorem factor {xs : List Nat} (ne : xs ≠ []) (work : Nat → Costs)
    {n} (h : separate xs work n) :
    ∃ m, single xs work m ∧ xs.length * (m-1) ≤ n := by
  obtain ⟨pay,ok,rfl⟩ := h
  obtain ⟨i,hi,le⟩ := affordable xs pay ne
  exact ⟨pay i+2,⟨i,hi,pay i,ok i hi,rfl⟩,by rw [show pay i+2-1=pay i+1 by omega,Nat.mul_succ]; omega⟩

theorem saving {xs : List Nat} (count : xs.length = 16) (work : Nat → Costs) :
    Saves (separate xs work) (single xs work) 14 := by
  intro n hn
  obtain ⟨m,hm,le⟩ := factor (by intro h; simp [h] at count) work hn
  rw [count] at le
  refine ⟨m,hm,?_⟩
  obtain ⟨_,_,_,_,rfl⟩ := hm
  omega

end ProgressExample
