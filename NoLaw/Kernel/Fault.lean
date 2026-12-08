import NoLaw.Kernel.Basic

/-!
# Faults, by family

Every fault found has a kind, which places it in one of five families (SCHEMA.md 7):

* **reference**: a reference that cannot be followed: it names a paragraf or a ledd, nr. or bokstav that does not exist
  (`danglingRef`), or one that is repealed (`refToRepealed`) or not yet in force (`refToFuture`); a forskrift whose
  `Hjemmel:` cites a law or paragraf that is missing, repealed or not yet in force (`invalidHjemmel`); or a reference
  that exists but cannot be the one meant (`wrongReference`);
* **numbering**: two paragrafs or nodes with one designation, a bokstav or nr. skipped in a list, a numbered ledd whose
  "(N)" is not its position;
* **wording**: the words are wrong as written (a wrong, missing or doubled word);
* **logic**: the rules, read together, cannot all hold (a contradiction, a circular definition, a term used as defined
  but never defined, a condition that can never be met, numbers that disagree, one term with two meanings);
* **outdated**: the words still read as live but describe a world that is gone (a deadline long passed, a body that no
  longer exists under that name, a county name from before the 2020 mergers or the 2024 splits).

Each fault carries `Evidence`. For the reference and numbering families the evidence is the structure itself and
`Evidence.check` proves the fault (`decide +kernel`); `Evidence.fits` checks that the evidence is evidence of the kind
claimed. For the others it is a quoted reading that a second, independent reading confirmed, or a fixed check of the
words, which `check` only records.
-/

namespace NoLaw

inductive Family where
  | reference | numbering | wording | logic | outdated
  deriving DecidableEq, Repr, Inhabited

inductive FaultKind where
  | danglingRef | refToRepealed | refToFuture | wrongReference | invalidHjemmel
  | duplicateDesignation | skippedDesignation | numeratorMismatch
  | draftingError
  | contradiction | circularDefinition | undefinedTerm | impossibleCondition | numbersDisagree | termTwoMeanings
  | deadlinePassed | defunctBody | oldCountyName
  deriving DecidableEq, Repr, Inhabited

def FaultKind.family : FaultKind → Family
  | .danglingRef | .refToRepealed | .refToFuture | .wrongReference | .invalidHjemmel => .reference
  | .duplicateDesignation | .skippedDesignation | .numeratorMismatch => .numbering
  | .draftingError => .wording
  | .contradiction | .circularDefinition | .undefinedTerm | .impossibleCondition | .numbersDisagree
  | .termTwoMeanings => .logic
  | .deadlinePassed | .defunctBody | .oldCountyName => .outdated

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
  /-- the act at `ci` has no paragraf `para`, and it keeps its repealed paragrafs (outcome `missingPara`) -/
  | noPara (cat : List Act) (ci : Nat) (id para : String)
  /-- the act at `ci` has no paragraf `para`, and it is known to drop repealed paragrafs (outcome `absent`) -/
  | absent (cat : List Act) (ci : Nat) (id para : String)
  /-- the paragraf at the place exists, and no paragraf with its designation has the node `path` (outcome
  `missingSub`) -/
  | noSub (at_ : Loc) (path : String)
  /-- the place exists and carries status `s`, no place with its designation is live, and for `repealed` none is future
  either: `s` is the best status among the rows that share the place (outcomes `repealed`, `future`; SCHEMA.md 6) -/
  | status (l : Loc) (s : Status)
  /-- the designation at the place occurs twice: two paragrafs (the place is a paragraf), or two nodes in force in one
  paragraf in force with the place's designation -/
  | duplicate (l : Loc)
  /-- a designation is skipped: `before` and `after` exist and `skipped` does not, as paragrafs of the act (the place
  is a paragraf) or as nodes of one paragraf with the place's designation -/
  | gap (l : Loc) (before skipped after : String)
  /-- the place is a ledd at path `ledd-n` of a paragraf with its designation, and its label (the numerator "(N)") is
  not `n` -/
  | numerator (l : Loc) (n : Nat)
  /-- the words carry `marker`, the outdated words (a defunct body, an old county name). Both are lists of characters,
  so that a false claim fails fast: `decide` explains a failure by unfolding, and unfolding `String.toList` of a literal
  runs out of memory -/
  | mentions (words marker : List Char)
  /-- a reading of the quoted words confirmed by a second, independent reading, or a fixed check the structure cannot
  prove (a reference to an act not in the corpus); the kernel checks only that it quotes words -/
  | recorded (quote why : String)
  deriving Repr, Inhabited

/-- What the kernel can check about a piece of evidence. For the structural forms this is the fault itself. -/
def Evidence.check : Evidence → Bool
  | .noPara cat ci id p =>
    match actAt cat ci id with
    | some c => p != "" && !c.dropsRepealed && !c.paras.any (fun a => a.id == p)
    | none => false
  | .absent cat ci id p =>
    match actAt cat ci id with
    | some c => p != "" && c.dropsRepealed && !c.paras.any (fun a => a.id == p)
    | none => false
  | .noSub l p => l.valid && l.para != "" && l.path == "" && p != "" &&
      (match actAt l.cat l.ci l.act with | some c => !c.has l.para p | none => false)
  | .status l s => s != .inForce && l.valid && l.carries s &&
      (match actAt l.cat l.ci l.act with
       | some c => !c.live l.para l.path && (s != .repealed || !c.carries l.para l.path .future)
       | none => false)
  | .duplicate l => l.valid &&
      (match actAt l.cat l.ci l.act with
       | some c =>
         if l.path == "" then decide (c.count l.para ≥ 2)
         else c.paras.any (fun a => a.id == l.para && a.status == .inForce &&
           decide ((a.subs.filter (fun x => x.path == l.path && x.status == .inForce)).length ≥ 2))
       | none => false)
  | .gap l a p b => a != "" && b != "" && l.valid &&
      (match actAt l.cat l.ci l.act with
       | some c =>
         if l.path == "" then c.has a "" && !c.has p "" && c.has b ""
         else c.paras.any (fun x => x.id == l.para && x.has a && !x.has p && x.has b)
       | none => false)
  | .numerator l n => l.valid && l.path == "ledd-" ++ toString n &&
      (match actAt l.cat l.ci l.act with
       | some c => c.paras.any (fun a => a.id == l.para && a.subs.any (fun x => x.path == l.path && x.label != toString n))
       | none => false)
  | .mentions w m => infix? m w && !m.isEmpty
  | .recorded q _ => q != ""

/-- Whether the evidence proves the fault (as opposed to recording a reviewed reading or a fact). -/
def Evidence.proves : Evidence → Bool
  | .recorded _ _ | .mentions _ _ => false
  | _ => true

/-- Whether the evidence is evidence of a fault of kind `k`: a missing paragraf proves a dangling reference or an
invalid hjemmel, not a repealed one; a repealed target proves `refToRepealed`, not `refToFuture`; and so on. An absent
paragraf (in an act that drops repealed ones) may be read as either, so the fault reading decides. -/
def Evidence.fits (e : Evidence) (k : FaultKind) : Bool :=
  match e with
  | .noPara .. | .noSub .. => k == .danglingRef || k == .invalidHjemmel
  | .absent .. => k == .danglingRef || k == .refToRepealed || k == .invalidHjemmel
  | .status _ s =>
    (k == .refToRepealed && s == .repealed) || (k == .refToFuture && s == .future) ||
    (k == .invalidHjemmel && (s == .repealed || s == .future))
  | .duplicate .. => k == .duplicateDesignation
  | .gap .. => k == .skippedDesignation
  | .numerator .. => k == .numeratorMismatch
  | .mentions .. => k.family == .outdated
  | .recorded .. => k.family != .numbering

structure Fault where
  /-- stable id (from `faults.jsonl`) -/
  id : String
  kind : FaultKind
  /-- where the faulty words are -/
  site : Loc
  /-- the words (quoted from the text) -/
  words : String
  evidence : Evidence
  /-- one line for a reader -/
  note : String := ""
  deriving Repr, Inhabited

def Fault.ok (f : Fault) : Bool := f.site.valid && f.evidence.check && f.evidence.fits f.kind

/-- A reference that does not land on a live place, with the structural evidence of what is there instead: the
resolver's outcome (`missingPara`, `absent`, `missingSub`, `repealed`, `future`) proved, whether or not it becomes a
fault. -/
structure Miss where
  src : Loc
  ev : Evidence
  deriving Repr, Inhabited

def Miss.ok (m : Miss) : Bool := m.src.valid && m.ev.proves && m.ev.check

end NoLaw
