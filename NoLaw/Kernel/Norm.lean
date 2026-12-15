import NoLaw.Kernel.Basic

/-!
# Rules

A `Norm` is one rule stated by one node (a ledd, a bokstav, ...), in the vocabulary of `NKind` (SCHEMA.md 8): who it
binds or empowers, what it requires, forbids, allows or does, under which conditions and with which exceptions. It cites
(`refs`) the places it relies on, so a rule cannot point at a place that does not exist; `quote` is the node's own
words. The generated modules give a rule only its kind (`Norm.of`): its words stay in `results/rules.jsonl.gz`, and
the theorems are about where rules sit, not what they say.

`Coverage` accounts for one paragraf: an `Item` per node with words of its own, holding the rules it states (none, for a
lead-in completed by the list below it), or marked as not yet read. Its theorems prove that every item sits on a node of
this paragraf that exists, that every place a rule cites exists, and that every node in force has its item.
-/

namespace NoLaw

/-- plikt (duty), forbud (prohibition), adgang (permission), kompetanse (power to decide or make rules), rettighet
(right), unntak (exception), definisjon (definition), straff (penalty), virkning (legal effect). -/
inductive NKind where
  | plikt | forbud | adgang | kompetanse | rettighet | unntak | definisjon | straff | virkning
  deriving DecidableEq, Repr, Inhabited

structure Norm where
  kind : NKind
  who : String
  what : String
  cond : List String := []
  exc : List String := []
  refs : List Loc := []
  quote : String
  deriving Repr, Inhabited

/-- A rule known by its kind alone. -/
def Norm.of (k : NKind) : Norm := { kind := k, who := "", what := "", quote := "" }

/-- One node and the rules it states (`read = false`: not yet read, no claim either way). -/
structure Item where
  loc : Loc
  rules : List Norm
  read : Bool := true
  deriving Repr, Inhabited

/-- `xs` occurs in `ys` in order. -/
def subseq : List (Option Nat) → List (Option Nat) → Bool
  | [], _ => true
  | _ :: _, [] => false
  | a :: as, b :: bs => if a == b then subseq as bs else subseq (a :: as) bs

/-- Positions of the nodes in force of a paragraf from position `i` on. Elided nodes have no words to read. -/
def liveFrom : List Sub → Nat → List (Option Nat)
  | [], _ => []
  | x :: xs, i => if x.status == .inForce then some i :: liveFrom xs (i + 1) else liveFrom xs (i + 1)

/-- Positions of the nodes in force of a paragraf whose position lies in [lo, hi), the paragraf itself (`none`) first
when lo = 0. -/
def liveIdx (a : Para) (lo hi : Nat) : List (Option Nat) :=
  (if lo == 0 && a.status == .inForce then [none] else []) ++
    (liveFrom a.subs 0).filter (fun o => match o with | some i => lo <= i && i < hi | none => false)

/-- One paragraf's rules, or the part of them whose nodes lie at positions [lo, hi) (paragrafs with more than 400
nodes are accounted for in parts; the last part has `hi` at least the number of nodes). -/
structure Coverage where
  /-- the paragraf, as a place -/
  at_ : Loc
  items : List Item
  lo : Nat := 0
  hi : Nat
  deriving Repr, Inhabited

/-- The paragraf exists; every item sits on a node of it that exists; every place a rule cites exists. -/
def Coverage.ok (c : Coverage) : Bool :=
  c.at_.valid && c.items.all (fun it =>
    it.loc.act == c.at_.act && it.loc.pi == c.at_.pi && it.loc.valid && it.rules.all (fun n => n.refs.all Loc.valid))

/-- Every node in force in the range has its item, in order: the list of what must be covered is computed from the
paragraf itself, not written by the generator. -/
def Coverage.complete (c : Coverage) : Bool :=
  match c.at_.paraOf with
  | none => false
  | some a => subseq (liveIdx a c.lo c.hi) (c.items.map (fun it => it.loc.idx))

/-- The parts of a paragraf's coverage tile it: they start at 0, each starts where the one before ends, and the last
reaches the end of the paragraf. -/
def Coverage.tiles (cs : List Coverage) : Bool :=
  match cs with
  | [] => false
  | c :: _ =>
    c.lo == 0 &&
    (cs.zip cs.tail).all (fun p => p.1.hi == p.2.lo && p.1.at_.pi == p.2.at_.pi && p.1.at_.act == p.2.at_.act) &&
    match cs.getLast? with
    | none => false
    | some l => match l.at_.paraOf with
      | none => false
      | some a => decide (a.subs.length ≤ l.hi)

end NoLaw
