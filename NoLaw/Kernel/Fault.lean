import NoLaw.Kernel.Basic

/-!
# Faults, by logical kind

Every fault found has a kind, which places it in one of five families:

* **reference**: a trimitere that cannot be followed (it names an article or subdivision that does not exist in an act
  in force, or something repealed, removed or no longer in effect, or a whole act that was repealed), or one that exists
  but cannot be the one meant;
* **structure**: the numbering itself is broken (two subdivisions or articles with one designation, a skipped
  designation, parentheses opened and never closed);
* **text**: the words are wrong as written (a typo, a missing or doubled word, a wrong word);
* **logic**: the rules, read together, cannot all hold (a contradiction, a circular definition, a term used as
  defined but never defined, a condition that can never be met, numbers that disagree, one term defined twice for the
  same scope);
* **currency**: the words still read as live but describe a world that is gone (a deadline long passed, a provision
  whose fixed term has ended, a body that no longer exists under that name, an amount in old lei, and a provision the
  Constitutional Court found unconstitutional that the text still carries after the 45 days of Constituția art. 147
  alin. (1) ran out).

Each fault carries `Evidence`. For the reference and structure families the evidence is the official structure
itself and `Evidence.check` proves the fault (`decide +kernel`); for the others it is a quoted reading that a second,
independent reading confirmed, or the words themselves, which `check` only records.
-/

namespace NoLaw

inductive Family where
  | reference | structure | text | logic | currency
  deriving DecidableEq, Repr, Inhabited

inductive FaultKind where
  | danglingRef | refToInactive | wrongReference
  | duplicateDesignation | duplicateArticle | designationGap | unbalancedParens
  | draftingError
  | contradiction | circular | undefinedTerm | impossibleCondition | numericInconsistency | conflictingDefinition
  | expired | sunset | staleName | staleCurrency | heldUnconstitutional
  deriving DecidableEq, Repr, Inhabited

def FaultKind.family : FaultKind → Family
  | .danglingRef | .refToInactive | .wrongReference => .reference
  | .duplicateDesignation | .duplicateArticle | .designationGap | .unbalancedParens => .structure
  | .draftingError => .text
  | .contradiction | .circular | .undefinedTerm | .impossibleCondition | .numericInconsistency
  | .conflictingDefinition => .logic
  | .expired | .sunset | .staleName | .staleCurrency | .heldUnconstitutional => .currency

/-- Parenthesis balance of some words: (final depth, lowest depth reached). -/
def parenBalance (w : List Char) : Int × Int :=
  w.foldl (fun (d, lo) c =>
    let d' := if c = '(' then d + 1 else if c = ')' then d - 1 else d
    (d', min lo d')) (0, 0)

/-- `m` occurs in `w`. -/
def infix? : List Char → List Char → Bool
  | m, w => m.isPrefixOf w || match w with
    | [] => false
    | _ :: ws => infix? m ws

/-- The act at a catalogue place, when its id matches. -/
def actAt (cat : List Act) (ci : Nat) (id : String) : Option Act :=
  match nth cat ci with
  | some c => if c.id == id then some c else none
  | none => none

inductive Evidence where
  /-- the act at `ci` is in force and has no article `art` -/
  | noArt (cat : List Act) (ci : Nat) (id art : String)
  /-- the article at the place exists, act and article in force, and has no subdivision `path` -/
  | noSub (at_ : Loc) (path : String)
  /-- the place exists and is not in force (repealed, removed, ceased to have effect, suspended) -/
  | inactive (l : Loc)
  /-- the act at `ci` exists in the catalogue and is not in force; the reference names it or an article of it -/
  | actInactive (cat : List Act) (ci : Nat) (id : String)
  /-- two subdivisions in force of one article in force carry the same path -/
  | duplicate (at_ : Loc) (path : String)
  /-- two articles of one act carry the same designation -/
  | dupArt (cat : List Act) (ci : Nat) (id art : String)
  /-- a designation is skipped: the article has `before` and `after` and not `skipped`, which falls between them -/
  | gap (at_ : Loc) (before skipped after : String)
  /-- the subdivision's own words from a parenthesis that no later ")" closes (up to 120 characters): they open more
  parentheses than they close (list labels such as "a)" only ever close one, so the count stands) -/
  | parens (words : List Char)
  /-- a reading of the quoted words, confirmed by a second, independent reading against the text -/
  | reading (quote why : String)
  /-- the same term defined at `other` too, for an overlapping scope that neither definition narrows -/
  | overlap (other : Loc) (term why : String)
  /-- the words around `marker` (an amount in old lei, words the Constitutional Court struck; up to 40 characters on
  each side, from the subdivision's own words); `fact` says why they are not current: the kernel checks that the words
  carry the marker, the fact is recorded -/
  | mentions (words marker : List Char) (fact : String)
  deriving Repr, Inhabited

/-- What the kernel can check about a piece of evidence. For the structural forms this is the fault itself. -/
def Evidence.check : Evidence → Bool
  | .noArt cat ci id art =>
    match actAt cat ci id with
    | some c => c.status == .inForce && !c.arts.any (fun a => a.id == art)
    | none => false
  | .noSub l p => l.inForce && l.path == "" && (match l.artOf with | some a => !a.has p | none => false)
  | .inactive l => l.valid && !l.inForce
  | .actInactive cat ci id =>
    match actAt cat ci id with
    | some c => c.status != .inForce
    | none => false
  | .duplicate l p => l.valid && (match l.artOf with
      | some a => a.status == .inForce && decide ((a.subs.filter (fun x => x.1 == p && x.2 == .inForce)).length ≥ 2)
      | none => false)
  | .dupArt cat ci id art =>
    match actAt cat ci id with
    | some c => decide (c.count art ≥ 2)
    | none => false
  | .gap l a p b => l.valid && (match l.artOf with | some x => x.has a && !x.has p && x.has b | none => false)
  | .parens w => let (d, _) := parenBalance w; d > 0
  | .reading q _ => q != ""
  | .overlap o t _ => o.valid && t != ""
  | .mentions w m f => infix? m w && !m.isEmpty && f != ""

/-- Whether the evidence proves the fault (as opposed to recording a reviewed reading or a fact). -/
def Evidence.proves : Evidence → Bool
  | .reading _ _ | .overlap _ _ _ | .mentions _ _ _ => false
  | _ => true

structure Fault where
  /-- stable id (hash of kind, place and words) -/
  id : String
  kind : FaultKind
  /-- where the faulty words are -/
  site : Loc
  /-- the words (quoted from the official text) -/
  words : String
  evidence : Evidence
  /-- one line for a reader -/
  note : String := ""
  deriving Repr, Inhabited

def Fault.ok (f : Fault) : Bool := f.site.valid && f.evidence.check

end NoLaw
