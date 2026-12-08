import NoLaw.Kernel.Basic

/-!
# Rules

A `Norm` is one rule stated by one subdivision, in the vocabulary of `NKind`: who bears it, what it requires, allows or
does, under which conditions and exceptions, when, how much, and where a definition applies. It cites (`refs`) the
places it relies on, so a rule cannot point at a subdivision that does not exist; `quote` is the subdivision's own words,
copied exactly (checked against the official text when the module is generated).

`Coverage` accounts for one article: an `Item` per subdivision with words of its own, holding the rules it states (none,
for a lead-in completed by the subdivisions below it), or marked as not yet read. Its theorems prove that every item
sits on a subdivision of this article that exists, that every place a rule cites exists, and that every subdivision
with words has its item.
-/

namespace NoLaw

inductive NKind where
  | duty | prohibition | permission | power | right | exemption | definition | penalty | effect | establishment
  | appropriation | procedure | purpose | amendment | revocation | commencement | other
  deriving DecidableEq, Repr, Inhabited

structure Norm where
  kind : NKind
  who : String
  what : String
  cond : List String := []
  exc : List String := []
  when : String := ""
  amt : String := ""
  scope : String := ""
  refs : List Loc := []
  quote : String
  deriving Repr, Inhabited

/-- One subdivision and the rules it states (`read = false`: not yet read, no claim either way). -/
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

/-- Positions of the subdivisions in force of an article from position `i` on (`none`: the caput). -/
def liveFrom : List (String × Status) → Nat → List (Option Nat)
  | [], _ => []
  | x :: xs, i => if x.2 == .inForce then some i :: liveFrom xs (i + 1) else liveFrom xs (i + 1)

/-- Positions of the subdivisions in force of an article whose position lies in [lo, hi), the caput first when lo = 0. -/
def liveIdx (a : Art) (lo hi : Nat) : List (Option Nat) :=
  (if lo == 0 && a.status == .inForce then [none] else []) ++
    (liveFrom a.subs 0).filter (fun o => match o with | some i => lo <= i && i < hi | none => false)

/-- One article's rules, or the part of them whose subdivisions lie at positions [lo, hi) (articles with more than
400 subdivisions are accounted for in parts; the last part has `hi` at least the number of subdivisions). -/
structure Coverage where
  /-- the article, as a place (its caput) -/
  at_ : Loc
  items : List Item
  lo : Nat := 0
  hi : Nat
  deriving Repr, Inhabited

/-- The article exists; every item sits on a subdivision of it that exists; every place a rule cites exists. -/
def Coverage.ok (c : Coverage) : Bool :=
  c.at_.valid && c.items.all (fun it =>
    it.loc.act == c.at_.act && it.loc.ai == c.at_.ai && it.loc.valid && it.rules.all (fun n => n.refs.all Loc.valid))

/-- Every subdivision in force in the range has its item, in order: the list of what must be covered is computed from
the article itself, not written by the generator. -/
def Coverage.complete (c : Coverage) : Bool :=
  match c.at_.artOf with
  | none => false
  | some a => subseq (liveIdx a c.lo c.hi) (c.items.map (fun it => it.loc.idx))

/-- The parts of an article's coverage tile it: they start at 0, each starts where the one before ends, and the last
reaches the end of the article. -/
def Coverage.tiles (cs : List Coverage) : Bool :=
  match cs with
  | [] => false
  | c :: _ =>
    c.lo == 0 &&
    (cs.zip cs.tail).all (fun p => p.1.hi == p.2.lo && p.1.at_.ai == p.2.at_.ai && p.1.at_.act == p.2.at_.act) &&
    match cs.getLast? with
    | none => false
    | some l => match l.at_.artOf with
      | none => false
      | some a => decide (a.subs.length ≤ l.hi)

end NoLaw
