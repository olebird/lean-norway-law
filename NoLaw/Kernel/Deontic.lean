import NoLaw.Kernel.Basic

/-!
# Rules in a form Lean can reason about, and clashes between them (Plan K)

`Norm` (Norm.lean) keeps a rule's words; Lean cannot compare words. A `DNorm` is the same rule translated into a small
formal language: a party (`who`) must, must not or may do an action (`act`), done with a number in a span (`how`: a
deadline in days, an amount in kroner, a height in metres; any number when the rule names none), when the facts in
`facts` hold, none of the exceptions in `exc` hold, and the situation's quantities lie in the spans of `qty`.
Parties, actions, facts and quantities are numbers from a vocabulary that is generated beside the rules; two phrasings
that mean the same thing share a number, and that merging is data that can be read and reverted, not a proof.

**What Lean decides here, and what it does not.** The translation from Norwegian is the AI's (Plan K, step 3) and is
trusted. Given the translation, everything below is decided by Lean and proved sound once:
* `DNorm.applies`: a rule applies in a situation (`Sit`), and `DNorm.obeyed`: a party's conduct obeys it.
* `clash`: there is a situation where both rules apply and no conduct obeys both (`clash_sound`). The situation is
  computed (`witness`) and checked, so a `clash` claim is a proof, not a guess.
* `permits`: one rule allows a way of acting that the other forbids, in a situation where both apply
  (`permits_sound`).
* `narrower`: every situation where one rule applies is one where the other applies (`narrower_sound`), which is what
  lex specialis needs.
* `winner`: which rule prevails, by lex superior (a lov over a forskrift), lex specialis (the narrower rule) and lex
  posterior (the later act), in that order. It reads the kind and date from the act's id. The date is the act's date,
  not the date the § was last amended, so `later` is the weakest of the three.
* `Buckets.ok` (`same_bucket`): rules are grouped by party and action, and any two rules with the same party and action
  sit in the same group, so `findings`, which looks at every pair within each group, misses no pair that could clash.

A rule binds one party; a clash between two parties' duties (the kommune must, the owner must not) is not modelled.
A party does an action once, with one number: two duties to act with numbers in disjoint spans clash; two deadlines
(0 to 21 days, 0 to 42 days) do not.
-/

namespace NoLaw

/-- must (plikt), must not (forbud), may (adgang, rettighet). -/
inductive Mod where
  | must | mustNot | may
  deriving DecidableEq, Repr, Inhabited

/-- A span of whole numbers, closed at both ends; `none` leaves that end open. -/
structure Span where
  lo : Option Int := none
  hi : Option Int := none
  deriving DecidableEq, Repr, Inhabited

namespace Span

def mem (s : Span) (v : Int) : Bool :=
  (match s.lo with | none => true | some l => decide (l ≤ v)) &&
  (match s.hi with | none => true | some h => decide (v ≤ h))

/-- No number lies in both. -/
def disjoint (a b : Span) : Bool :=
  (match a.hi, b.lo with | some h, some l => decide (h < l) | _, _ => false) ||
  (match b.hi, a.lo with | some h, some l => decide (h < l) | _, _ => false)

/-- Every number in `a` is in `b`. -/
def sub (a b : Span) : Bool :=
  (match b.lo with | none => true | some l => match a.lo with | none => false | some l' => decide (l ≤ l')) &&
  (match b.hi with | none => true | some h => match a.hi with | none => false | some h' => decide (h' ≤ h))

/-- Both bounds together. -/
def meet (a b : Span) : Span :=
  { lo := match a.lo, b.lo with | some x, some y => some (max x y) | some x, none => some x | none, y => y,
    hi := match a.hi, b.hi with | some x, some y => some (min x y) | some x, none => some x | none, y => y }

/-- A number to try: the lower end, else the upper end, else 0. It lies in the span when the span is not empty. -/
def pick (s : Span) : Int := match s.lo, s.hi with | some l, _ => l | none, some h => h | none, none => 0

theorem disjoint_sound {a b : Span} {v : Int} (h : a.disjoint b = true) (ha : a.mem v = true) : b.mem v = false := by
  cases a with | mk alo ahi => cases b with | mk blo bhi =>
  cases alo <;> cases ahi <;> cases blo <;> cases bhi <;> simp_all [disjoint, mem] <;> omega

theorem sub_sound {a b : Span} {v : Int} (h : a.sub b = true) (ha : a.mem v = true) : b.mem v = true := by
  cases a with | mk alo ahi => cases b with | mk blo bhi =>
  cases alo <;> cases ahi <;> cases blo <;> cases bhi <;> simp_all [sub, mem] <;> omega

end Span

/-- A situation: the facts that hold, and the value of each quantity it fixes. -/
structure Sit where
  facts : List Nat
  qty : List (Nat × Int)
  deriving Repr, Inhabited

/-- The value of quantity `q`, if the situation fixes it. -/
def Sit.val (s : Sit) (q : Nat) : Option Int := (s.qty.find? (·.1 == q)).map (·.2)

/-- A rule in formal form. `id` is its position in the generated list, `at_` the node that states it, `basis` the acts
its act is made under (its hjemmel, from the catalogue), `cites` the paragrafs (act, §) its node or the nodes below it
refer to (from `refs.jsonl`, references the resolver found in force), `quote` its words (`rules.jsonl`). -/
structure DNorm where
  id : Nat
  at_ : Loc
  mod : Mod
  who : Nat
  act : Nat
  how : Span := {}
  facts : List Nat := []
  exc : List Nat := []
  qty : List (Nat × Span) := []
  basis : List String := []
  cites : List (String × String) := []
  quote : String := ""
  deriving Repr, Inhabited

/-- Conduct: for each party and action, the number it was done with, or `none` when it was not done. -/
abbrev Conduct := Nat → Nat → Option Int

namespace DNorm

def applies (r : DNorm) (s : Sit) : Bool :=
  r.facts.all (fun f => s.facts.contains f) && r.exc.all (fun f => !s.facts.contains f) &&
  r.qty.all (fun p => match s.val p.1 with | some v => p.2.mem v | none => false)

def obeyed (r : DNorm) (c : Conduct) : Prop :=
  match r.mod with
  | .must => ∃ v, c r.who r.act = some v ∧ r.how.mem v = true
  | .mustNot => ∀ v, c r.who r.act = some v → r.how.mem v = false
  | .may => True

/-- Party and action, as one number: an action's number stays below a million (`wf`), so the key determines both. -/
def key (r : DNorm) : Nat := r.who * 1000000 + r.act

def wf (r : DNorm) : Bool := decide (r.act < 1000000)

theorem key_eq {a b : DNorm} (ha : a.wf = true) (hb : b.wf = true) (h : a.key = b.key) : a.who = b.who ∧ a.act = b.act := by
  simp [wf, key] at ha hb h; omega

/-- The situation tried for two rules: every fact both require, and each quantity at a number allowed by both. -/
def witness (a b : DNorm) : Sit :=
  let qs := a.qty ++ b.qty
  { facts := a.facts ++ b.facts,
    qty := qs.map (fun p => (p.1, (qs.filter (·.1 == p.1)).foldl (fun s x => s.meet x.2) ({} : Span) |>.pick)) }

/-- The two duties cannot both be obeyed by any conduct of the party. -/
def incompatible (a b : DNorm) : Bool :=
  a.who == b.who && a.act == b.act &&
  match a.mod, b.mod with
  | .must, .must => a.how.disjoint b.how
  | .must, .mustNot => a.how.sub b.how
  | .mustNot, .must => b.how.sub a.how
  | _, _ => false

/-- A clash: in the computed situation both rules apply, and no conduct obeys both. -/
def clash (a b : DNorm) : Bool := incompatible a b && a.applies (witness a b) && b.applies (witness a b)

/-- `a` allows a way of acting that `b` forbids, in the computed situation where both apply. -/
def permits (a b : DNorm) : Bool :=
  a.mod == .may && b.mod == .mustNot && a.who == b.who && a.act == b.act &&
  a.how.mem (a.how.meet b.how).pick && b.how.mem (a.how.meet b.how).pick &&
  a.applies (witness a b) && b.applies (witness a b)

/-- The same rule twice: everything but the place and the words is equal. -/
def same (a b : DNorm) : Bool :=
  a.mod == b.mod && a.who == b.who && a.act == b.act && a.how == b.how && a.facts == b.facts &&
  a.exc == b.exc && a.qty == b.qty

/-- `a` applies only where `b` does: it requires every fact and exception of `b`, and a quantity span inside each of
`b`'s. -/
def narrower (a b : DNorm) : Bool :=
  b.facts.all (fun f => a.facts.contains f) && b.exc.all (fun f => a.exc.contains f) &&
  b.qty.all (fun p => a.qty.any (fun x => x.1 == p.1 && x.2.sub p.2))

theorem incompatible_sound {a b : DNorm} (h : incompatible a b = true) (c : Conduct) : ¬ (a.obeyed c ∧ b.obeyed c) := by
  intro ⟨oa, ob⟩
  unfold incompatible at h
  simp only [Bool.and_eq_true, beq_iff_eq] at h
  obtain ⟨⟨hw, hact⟩, hm⟩ := h
  unfold obeyed at oa ob
  cases ha : a.mod <;> cases hb : b.mod <;> rw [ha, hb] at hm <;> simp only [Bool.false_eq_true] at hm <;>
    rw [ha] at oa <;> rw [hb] at ob
  · obtain ⟨v, hv, hm1⟩ := oa
    obtain ⟨w, hw', hm2⟩ := ob
    rw [← hw, ← hact, hv] at hw'
    cases hw'
    have := Span.disjoint_sound hm hm1
    rw [this] at hm2; cases hm2
  · obtain ⟨v, hv, hm1⟩ := oa
    have h2 := ob v (by rw [← hw, ← hact]; exact hv)
    have := Span.sub_sound hm hm1
    rw [this] at h2; cases h2
  · obtain ⟨v, hv, hm1⟩ := ob
    have h2 := oa v (by rw [hw, hact]; exact hv)
    have := Span.sub_sound hm hm1
    rw [this] at h2; cases h2

/-- A clash is a situation where both rules apply and a proof that no conduct obeys both. -/
theorem clash_sound {a b : DNorm} (h : clash a b = true) :
    (∃ s, a.applies s = true ∧ b.applies s = true) ∧ ∀ c, ¬ (a.obeyed c ∧ b.obeyed c) := by
  unfold clash at h
  simp only [Bool.and_eq_true] at h
  exact ⟨⟨_, h.1.2, h.2⟩, incompatible_sound h.1.1⟩

/-- `a` allows, and `b` forbids, acting with one number, in a situation where both apply. -/
theorem permits_sound {a b : DNorm} (h : permits a b = true) :
    a.mod = .may ∧ b.mod = .mustNot ∧ a.who = b.who ∧ a.act = b.act ∧
    (∃ s, a.applies s = true ∧ b.applies s = true) ∧ ∃ v, a.how.mem v = true ∧ b.how.mem v = true := by
  unfold permits at h
  simp only [Bool.and_eq_true, beq_iff_eq] at h
  exact ⟨h.1.1.1.1.1.1.1, h.1.1.1.1.1.1.2, h.1.1.1.1.1.2, h.1.1.1.1.2, ⟨_, h.1.2, h.2⟩, _, h.1.1.1.2, h.1.1.2⟩

theorem narrower_sound {a b : DNorm} (h : narrower a b = true) (s : Sit) (ha : a.applies s = true) :
    b.applies s = true := by
  unfold narrower at h
  unfold applies at ha ⊢
  simp only [Bool.and_eq_true, List.all_eq_true, List.any_eq_true, List.contains_iff_mem, beq_iff_eq,
    Bool.not_eq_true'] at h ha ⊢
  obtain ⟨⟨hf, hu⟩, hq⟩ := h
  obtain ⟨⟨af, au⟩, aq⟩ := ha
  refine ⟨⟨fun f hm => af f (hf f hm), fun f hm => au f (hu f hm)⟩, fun p hp => ?_⟩
  obtain ⟨x, hx, hxq, hsub⟩ := hq p hp
  have := aq x hx
  rw [hxq] at this
  cases hv : s.val p.1 with
  | none => rw [hv] at this; cases this
  | some v => rw [hv] at this; simp only at this ⊢; exact Span.sub_sound hsub this

/-- 1 for a lov, 0 for a forskrift (read from the act's id). -/
def level (r : DNorm) : Nat := if r.at_.act.startsWith "lov/" then 1 else 0

/-- The act's date, as written in its id after "lov/" or "forskrift/" ("2008-06-27"). -/
def date (r : DNorm) : String :=
  ((r.at_.act.drop (if r.at_.act.startsWith "lov/" then 4 else 10)).take 10).toString

end DNorm

/-- Why one rule prevails: lex superior; a reference between the two (`cited`: when one rule's node refers to the
other's paragraf, the ban prevails if exactly one rule is a ban, since "kan … etter reglene i § 44" defers to § 44 and
"det ytes ikke … etter § 8-51" excepts from § 8-51; otherwise the rule referred to); lex specialis; lex posterior. -/
inductive Why where
  | superior | cited | special | later
  deriving DecidableEq, Repr, Inhabited

/-- `a`'s node refers to `b`'s paragraf. -/
def DNorm.refersTo (a b : DNorm) : Bool := a.cites.contains (b.at_.act, b.at_.para)

/-- Which rule of a pair prevails (`first`: the first), and why. `none`: the rules of the law of conflicts leave it open
(same level, neither refers to the other, neither narrower, same date). -/
def winner (a b : DNorm) : Option (Bool × Why) :=
  if a.level > b.level then some (true, .superior)
  else if b.level > a.level then some (false, .superior)
  else if (a.refersTo b || b.refersTo a) && a.mod == .mustNot && b.mod != .mustNot then some (true, .cited)
  else if (a.refersTo b || b.refersTo a) && b.mod == .mustNot && a.mod != .mustNot then some (false, .cited)
  else if a.refersTo b && !b.refersTo a then some (false, .cited)
  else if b.refersTo a && !a.refersTo b then some (true, .cited)
  else if a.narrower b && !b.narrower a then some (true, .special)
  else if b.narrower a && !a.narrower b then some (false, .special)
  else if decide (b.date < a.date) then some (true, .later)
  else if decide (a.date < b.date) then some (false, .later)
  else none

inductive FKind where
  | clash | permits | twice
  deriving DecidableEq, Repr, Inhabited

/-- One finding about a pair of rules, with the prevailing rule. `basis`: the losing rule is in a forskrift made under
the act of the winning rule, so the forskrift may go beyond its hjemmel. `inPara`: both rules are in the same paragraf,
where a pair that cannot both hold is almost always a rule and its exception, read without the exception. -/
structure Finding where
  a : DNorm
  b : DNorm
  kind : FKind
  win : Option (Bool × Why)
  basis : Bool
  inPara : Bool
  deriving Repr, Inhabited

/-- A forskrift rule that loses to a rule of the lov it is made under. -/
def beyondBasis (a b : DNorm) (w : Option (Bool × Why)) : Bool :=
  match w with
  | some (true, .superior) => b.basis.contains a.at_.act
  | some (false, .superior) => a.basis.contains b.at_.act
  | _ => false

/-- What the pair is, if anything: a clash, a permission against a prohibition (either way round), or the same rule in
two places. -/
def samePara (a b : DNorm) : Bool := a.at_.act == b.at_.act && a.at_.pi == b.at_.pi

def classify (a b : DNorm) : Option Finding :=
  if a.clash b then some ⟨a, b, .clash, winner a b, beyondBasis a b (winner a b), samePara a b⟩
  else if a.permits b then some ⟨a, b, .permits, winner a b, beyondBasis a b (winner a b), samePara a b⟩
  else if b.permits a then some ⟨b, a, .permits, winner b a, beyondBasis b a (winner b a), samePara a b⟩
  else if a.same b then some ⟨a, b, .twice, none, false, samePara a b⟩
  else none

/-- A finding by the rules' numbers, as the generated `report` theorems state them. -/
structure Brief where
  a : Nat
  b : Nat
  kind : FKind
  win : Option (Bool × Why)
  basis : Bool
  inPara : Bool
  deriving DecidableEq, Repr

def Finding.brief (f : Finding) : Brief := ⟨f.a.id, f.b.id, f.kind, f.win, f.basis, f.inPara⟩

def Finding.ok (f : Finding) : Bool :=
  match f.kind with
  | .clash => f.a.clash f.b
  | .permits => f.a.permits f.b
  | .twice => f.a.same f.b

/-- Every pair of a list, each once, in order. -/
def pairs {α : Type} : List α → List (α × α)
  | [] => []
  | x :: xs => xs.map (fun y => (x, y)) ++ pairs xs

theorem mem_pairs {α : Type} : ∀ {l : List α} {x y : α}, (x, y) ∈ pairs l → x ∈ l ∧ y ∈ l
  | [], _, _, h => by simp [pairs] at h
  | z :: zs, x, y, h => by
      simp only [pairs, List.mem_append, List.mem_map, Prod.mk.injEq] at h
      rcases h with ⟨w, hw, rfl, rfl⟩ | h
      · exact ⟨List.mem_cons_self .., List.mem_cons_of_mem _ hw⟩
      · have := mem_pairs h; exact ⟨List.mem_cons_of_mem _ this.1, List.mem_cons_of_mem _ this.2⟩

/-- Two different members of a list form a pair of it, one way round or the other. -/
theorem pairs_cover {α : Type} : ∀ {l : List α} {x y : α}, l.Nodup → x ∈ l → y ∈ l → x ≠ y →
    (x, y) ∈ pairs l ∨ (y, x) ∈ pairs l
  | [], _, _, _, hx, _, _ => by simp at hx
  | z :: zs, x, y, hn, hx, hy, hne => by
      simp only [pairs, List.mem_append, List.mem_map, Prod.mk.injEq]
      rw [List.nodup_cons] at hn
      rcases List.mem_cons.1 hx with rfl | hx' <;> rcases List.mem_cons.1 hy with rfl | hy'
      · exact absurd rfl hne
      · exact Or.inl (Or.inl ⟨y, hy', rfl, rfl⟩)
      · exact Or.inr (Or.inl ⟨x, hx', rfl, rfl⟩)
      · rcases pairs_cover hn.2 hx' hy' hne with h | h
        · exact Or.inl (Or.inr h)
        · exact Or.inr (Or.inr h)

/-- Rules grouped by party and action: each group holds its key, every rule in it has that key and is well formed,
and the keys rise strictly from group to group. -/
abbrev Buckets := List (Nat × List DNorm)

def Buckets.rising : Buckets → Bool
  | [] => true
  | [_] => true
  | x :: y :: rest => decide (x.1 < y.1) && Buckets.rising (y :: rest)

def Buckets.ok (bs : Buckets) : Bool :=
  bs.all (fun b => b.2.all (fun r => r.wf && r.key == b.1)) && Buckets.rising bs

theorem Buckets.rising_lt : ∀ {x : Nat × List DNorm} {rest : Buckets}, Buckets.rising (x :: rest) = true →
    ∀ y ∈ rest, x.1 < y.1
  | _, [], _, _, hy => by simp at hy
  | x, z :: rest, h, y, hy => by
      simp only [Buckets.rising, Bool.and_eq_true, decide_eq_true_eq] at h
      rcases List.mem_cons.1 hy with rfl | hy'
      · exact h.1
      · exact Nat.lt_trans h.1 (Buckets.rising_lt h.2 y hy')

/-- Two rules with the same party and action sit in the same group: looking at the pairs within each group misses no
pair with the same party and action. -/
theorem Buckets.same_bucket : ∀ {bs : Buckets}, bs.ok = true → ∀ {a b : DNorm} {x y : Nat × List DNorm},
    x ∈ bs → y ∈ bs → a ∈ x.2 → b ∈ y.2 → a.who = b.who → a.act = b.act → x = y
  | [], _, _, _, _, _, hx, _, _, _, _, _ => by simp at hx
  | z :: rest, h, a, b, x, y, hx, hy, ha, hb, hw, hact => by
      have hall : ∀ w ∈ z :: rest, ∀ r ∈ w.2, r.wf = true ∧ r.key = w.1 := by
        intro w hw r hr
        simp only [Buckets.ok, Bool.and_eq_true, List.all_eq_true, beq_iff_eq] at h
        exact h.1 w hw r hr
      have hka := (hall x hx a ha).2
      have hkb := (hall y hy b hb).2
      have hab : a.key = b.key := by simp [DNorm.key, hw, hact]
      have hr : Buckets.rising (z :: rest) = true := by
        simp only [Buckets.ok, Bool.and_eq_true] at h; exact h.2
      have hrest : Buckets.ok rest = true := by
        simp only [Buckets.ok, Bool.and_eq_true, List.all_eq_true] at h ⊢
        refine ⟨fun w hw => h.1 w (List.mem_cons_of_mem _ hw), ?_⟩
        cases rest with
        | nil => rfl
        | cons _ _ => simp only [Buckets.rising, Bool.and_eq_true] at hr; exact hr.2
      have lt := Buckets.rising_lt hr
      rcases List.mem_cons.1 hx with rfl | hx' <;> rcases List.mem_cons.1 hy with rfl | hy'
      · rfl
      · have := lt y hy'; omega
      · have := lt x hx'; omega
      · exact Buckets.same_bucket hrest hx' hy' ha hb hw hact

/-- Every finding in a group of rules: each pair is classified. -/
def findingsIn (rs : List DNorm) : List Finding := (pairs rs).filterMap (fun p => classify p.1 p.2)

/-- Every finding, group by group. -/
def findings (bs : Buckets) : List Finding := bs.flatMap (fun b => findingsIn b.2)

theorem classify_ok {a b : DNorm} {f : Finding} (h : classify a b = some f) : f.ok = true := by
  unfold classify at h
  split at h
  · cases h; simp [Finding.ok, *]
  · split at h
    · cases h; simp [Finding.ok, *]
    · split at h
      · cases h; simp [Finding.ok, *]
      · split at h
        · cases h; simp [Finding.ok, *]
        · cases h

/-- Each finding holds: a `clash` is a proved clash (`clash_sound`), `permits` a proved permission against a
prohibition (`permits_sound`), `twice` the same rule. -/
theorem findings_ok {bs : Buckets} : ∀ f ∈ findings bs, f.ok = true := by
  intro f hf
  simp only [findings, findingsIn, List.mem_flatMap, List.mem_filterMap] at hf
  obtain ⟨_, _, p, _, hp⟩ := hf
  exact classify_ok hp

end NoLaw
