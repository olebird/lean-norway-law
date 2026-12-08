/-!
# The kernel: acts, paragrafs, the nodes below them, places, references

Everything in `NoLaw` is built on these definitions. The generated modules state Norwegian law in force (lover and
sentrale forskrifter from Lovdata's open data) as data: every act with its paragrafs and their ledd, avsnitt, nr.,
bokstav and other list items (`Act`, `Para`, `Sub`), every reference read from the words (`Ref`), every rule (`Norm`,
in `Norm.lean`) and every fault found (`Fault`, in `Fault.lean`). Theorems beside the data are checked by Lean's
kernel with `decide +kernel`.

What a theorem here establishes:
* `Ref.ok`: the citing place exists, and the cited act, paragraf or node exists and is live (in force, or elided by
  Lovdata) in the structure as read (`Ref.ok_sound` states it in terms of `Act.has` and `Act.live`).
* Fault certificates prove a fault from the structure (the cited paragraf does not exist, the cited node is repealed
  or not yet in force, two nodes carry one designation, a ledd's number is not its position, ...). Every fault quotes
  its words.
* Rule theorems prove that each rule sits on a node that exists and that every node in force with words of its own is
  accounted for. The rule's content is a reading of the text, quoted word for word, not a proof.

A place (`Loc`) names its act by position in a catalogue bucket (`cat`, `ci`), its paragraf by position in the act
(`pi`) and its node by position in the paragraf (`idx`), so the kernel checks one entry at each level instead of
searching; `Loc.valid_sound` and `Loc.live_sound` show that the check at the positions implies the search. A place is
a witness: it shows that something exists. A claim that something does *not* exist or is *not* live searches every
paragraf with the designation instead (`Act.has`, `Act.live`, `Act.carries`), because a designation is not unique in
some acts (SCHEMA.md 6: a place shared by several rows takes the best status among them).
The catalogue buckets and every act's list of paragrafs are checked against the declarations themselves
(`NoLaw.Kernel.Index`): a list that leaves out or adds a declaration fails the build.

Designations and paths are kept as Lovdata writes them (SCHEMA.md 1 and 2) and are never parsed here: a paragraf is
`§3`, `§3-2a`, `§5A-1`, `a5` (artikkel 5); a node is a path of segments `ledd-N` (the N-th ledd, counted by position),
`avsnitt-N`, `nr-L`, `bokstav-L`, `romertall-L` and `punkt-L`, e.g. `ledd-2/nr-3/bokstav-a`, or `nr-1` for a list
directly under the paragraf.
-/

namespace NoLaw

/-- Status of an act, a paragraf or a node (SCHEMA.md 3): in force; repealed but still present as a heading,
"(Opphevet)" or "(Oppheva)"; adopted but not yet in force (`futureLegalArticle`, or an act whose commencement is left to
the King); or elided, its words left out by Lovdata as "– – –". A node below one that is not in force carries the
status of the one above it (the generator sees to it). -/
inductive Status where
  | inForce | repealed | future | elided
  deriving DecidableEq, Repr, Inhabited

/-- A reference to a place with this status lands on law in force. An elided ledd is in force: Lovdata leaves out its
words, not the ledd. -/
def Status.live : Status → Bool
  | .inForce | .elided => true
  | _ => false

/-- A node below a paragraf: its path ("ledd-2", "ledd-1/bokstav-a", "ledd-3/nr-2/bokstav-b"), its status and its
label as Lovdata writes it (for a numbered ledd the numerator "(2)", which should equal its position). -/
structure Sub where
  path : String
  status : Status
  label : String
  deriving Repr, Inhabited

/-- A paragraf: its designation ("§3", "§3-2a", "a5"), its status, and every node below it in document order. The
paragraf itself is the path "". -/
structure Para where
  id : String
  status : Status
  subs : List Sub
  deriving Repr, Inhabited

/-- An act: its Lovdata id ("lov/2005-06-17-62", "forskrift/2014-07-01-1019"), its status, whether it is known to drop
repealed paragrafs entirely instead of keeping them as "(Opphevet)" (valutalova keeps only §§ 4, 7, 8 and 10; a missing
paragraf there is "absent", SCHEMA.md 3), and its paragrafs in order. -/
structure Act where
  id : String
  status : Status
  dropsRepealed : Bool
  paras : List Para
  deriving Repr, Inhabited

/-- The entry at position `i` (from 0). -/
def nth {α : Type} : List α → Nat → Option α
  | [], _ => none
  | x :: _, 0 => some x
  | _ :: xs, n + 1 => nth xs n

theorem nth_mem {α : Type} : ∀ (l : List α) (i : Nat) (x : α), nth l i = some x → x ∈ l
  | [], _, _, h => by simp [nth] at h
  | y :: ys, 0, x, h => by
      simp only [nth, Option.some.injEq] at h
      subst h
      exact List.mem_cons.2 (Or.inl rfl)
  | y :: ys, i + 1, x, h => by
      simp only [nth] at h
      exact List.mem_cons.2 (Or.inr (nth_mem ys i x h))

namespace Para

/-- The node `path` exists ("" is the paragraf itself). -/
def has (a : Para) (path : String) : Bool :=
  path == "" || a.subs.any (fun x => x.path == path)

/-- The paragraf is live, and so is its node `path`. -/
def live (a : Para) (path : String) : Bool :=
  a.status.live && (path == "" || a.subs.any (fun x => x.path == path && x.status.live))

/-- How many nodes carry the path `path` (two means a duplicate designation). -/
def count (a : Para) (path : String) : Nat :=
  (a.subs.filter (fun x => x.path == path)).length

/-- The paragraf (path "") or its node `path` carries status `s`; a node also carries the status of its paragraf. -/
def carries (a : Para) (path : String) (s : Status) : Bool :=
  if path == "" then a.status == s else a.subs.any (fun x => x.path == path && (a.status == s || x.status == s))

end Para

namespace Act

/-- Paragraf `para` exists in the act and has the node `path` ("" with para "" is the act itself). -/
def has (a : Act) (para path : String) : Bool :=
  (para == "" && path == "") || a.paras.any (fun x => x.id == para && x.has path)

/-- The act is live, and so are paragraf `para` and its node `path`. -/
def live (a : Act) (para path : String) : Bool :=
  a.status.live && ((para == "" && path == "") || a.paras.any (fun x => x.id == para && x.live path))

/-- How many paragrafs carry the designation `para`. -/
def count (a : Act) (para : String) : Nat :=
  (a.paras.filter (fun x => x.id == para)).length

/-- The act, or the place `para` `path` in it, carries status `s`. A place is not unique in some acts (EU acts
consolidated into one forskrift, a treaty in two languages): every paragraf with the designation counts. -/
def carries (a : Act) (para path : String) (s : Status) : Bool :=
  a.status == s || a.paras.any (fun x => x.id == para && x.carries path s)

end Act

/-- A place in the law. `cat` is the catalogue bucket holding the act and `ci` its position there; `pi` is the
paragraf's position in the act (`none`: the act itself, with `para` and `path` empty, as for a `Hjemmel:` header);
`idx` the node's position in the paragraf (`none`: the paragraf itself, with `path` empty). -/
structure Loc where
  cat : List Act
  ci : Nat
  act : String
  pi : Option Nat
  para : String
  path : String
  idx : Option Nat
  deriving Repr, Inhabited

namespace Loc

/-- The paragraf a place names (when it exists). -/
def paraOf (l : Loc) : Option Para :=
  match nth l.cat l.ci with
  | none => none
  | some c =>
    match l.pi with
    | none => none
    | some j => nth c.paras j

/-- The node at the position inside paragraf `a` matches the path. -/
def subOk (a : Para) (path : String) (idx : Option Nat) : Bool :=
  match idx with
  | none => path == ""
  | some i =>
    match nth a.subs i with
    | some x => x.path == path
    | none => false

def subLive (a : Para) (path : String) (idx : Option Nat) : Bool :=
  a.status.live &&
  match idx with
  | none => path == ""
  | some i =>
    match nth a.subs i with
    | some x => x.path == path && x.status.live
    | none => false

/-- The place exists. -/
def valid (l : Loc) : Bool :=
  match nth l.cat l.ci with
  | none => false
  | some c =>
    c.id == l.act &&
    match l.pi with
    | none => l.para == "" && l.path == ""
    | some j =>
      match nth c.paras j with
      | none => false
      | some a => a.id == l.para && subOk a l.path l.idx

/-- The place exists and is live (the act, the paragraf and the node). -/
def live (l : Loc) : Bool :=
  match nth l.cat l.ci with
  | none => false
  | some c =>
    c.id == l.act && c.status.live &&
    match l.pi with
    | none => l.para == "" && l.path == ""
    | some j =>
      match nth c.paras j with
      | none => false
      | some a => a.id == l.para && subLive a l.path l.idx

/-- The act, the paragraf or the node at the place carries status `s`. -/
def carries (l : Loc) (s : Status) : Bool :=
  match nth l.cat l.ci with
  | none => false
  | some c =>
    c.status == s ||
    match l.pi with
    | none => false
    | some j =>
      match nth c.paras j with
      | none => false
      | some a =>
        a.status == s ||
        match l.idx with
        | none => false
        | some i =>
          match nth a.subs i with
          | some x => x.status == s
          | none => false

theorem subOk_has {a : Para} {p : String} {i : Option Nat} (h : subOk a p i = true) : a.has p = true := by
  cases i with
  | none =>
    simp only [subOk, beq_iff_eq] at h
    simp [Para.has, h]
  | some i =>
    simp only [subOk] at h
    cases hx : nth a.subs i with
    | none => simp [hx] at h
    | some x =>
      simp only [hx, beq_iff_eq] at h
      simp only [Para.has, Bool.or_eq_true, List.any_eq_true, beq_iff_eq]
      exact Or.inr ⟨x, nth_mem _ _ _ hx, h⟩

theorem subLive_live {a : Para} {p : String} {i : Option Nat} (h : subLive a p i = true) : a.live p = true := by
  simp only [subLive, Bool.and_eq_true] at h
  obtain ⟨hs, h⟩ := h
  cases i with
  | none =>
    simp only [beq_iff_eq] at h
    simp only [Para.live, Bool.and_eq_true, Bool.or_eq_true, beq_iff_eq]
    exact ⟨hs, Or.inl h⟩
  | some i =>
    cases hx : nth a.subs i with
    | none => simp [hx] at h
    | some x =>
      simp only [hx, Bool.and_eq_true, beq_iff_eq] at h
      simp only [Para.live, Bool.and_eq_true, Bool.or_eq_true, List.any_eq_true, beq_iff_eq]
      exact ⟨hs, Or.inr ⟨x, nth_mem _ _ _ hx, h⟩⟩

/-- A valid place names an act of the catalogue that has the paragraf and the node. -/
theorem valid_sound {l : Loc} (h : l.valid = true) : ∃ c ∈ l.cat, c.id = l.act ∧ c.has l.para l.path = true := by
  unfold valid at h
  split at h
  · contradiction
  · rename_i c hc
    simp only [Bool.and_eq_true, beq_iff_eq] at h
    obtain ⟨hid, h⟩ := h
    refine ⟨c, nth_mem _ _ _ hc, hid, ?_⟩
    split at h
    · simp only [Bool.and_eq_true, beq_iff_eq] at h
      simp [Act.has, h.1, h.2]
    · split at h
      · contradiction
      · rename_i a ha
        simp only [Bool.and_eq_true, beq_iff_eq] at h
        simp only [Act.has, Bool.or_eq_true, Bool.and_eq_true, beq_iff_eq, List.any_eq_true]
        exact Or.inr ⟨a, nth_mem _ _ _ ha, h.1, subOk_has h.2⟩

/-- A live place names an act of the catalogue in which the paragraf and the node are live. -/
theorem live_sound {l : Loc} (h : l.live = true) : ∃ c ∈ l.cat, c.id = l.act ∧ c.live l.para l.path = true := by
  unfold live at h
  split at h
  · contradiction
  · rename_i c hc
    simp only [Bool.and_eq_true, beq_iff_eq] at h
    obtain ⟨⟨hid, hst⟩, h⟩ := h
    refine ⟨c, nth_mem _ _ _ hc, hid, ?_⟩
    split at h
    · simp only [Bool.and_eq_true, beq_iff_eq] at h
      simp [Act.live, hst, h.1, h.2]
    · split at h
      · contradiction
      · rename_i a ha
        simp only [Bool.and_eq_true, beq_iff_eq] at h
        simp only [Act.live, Bool.and_eq_true, Bool.or_eq_true, beq_iff_eq, List.any_eq_true]
        exact ⟨hst, Or.inr ⟨a, nth_mem _ _ _ ha, h.1, subLive_live h.2⟩⟩

end Loc

/-- A reference read from the words (or the `Hjemmel:` header) at `src` to `dst`. -/
structure Ref where
  src : Loc
  dst : Loc
  deriving Repr, Inhabited

/-- A reference is sound when the citing place exists and the cited one exists and is live. -/
def Ref.ok (r : Ref) : Bool := r.src.valid && r.dst.live

theorem Ref.ok_sound {r : Ref} (h : r.ok = true) :
    (∃ c ∈ r.src.cat, c.id = r.src.act ∧ c.has r.src.para r.src.path = true) ∧
    (∃ c ∈ r.dst.cat, c.id = r.dst.act ∧ c.live r.dst.para r.dst.path = true) := by
  simp only [Ref.ok, Bool.and_eq_true] at h
  exact ⟨Loc.valid_sound h.1, Loc.live_sound h.2⟩

theorem Ref.all_sound {rs : List Ref} (h : rs.all Ref.ok = true) :
    ∀ r ∈ rs, (∃ c ∈ r.src.cat, c.id = r.src.act ∧ c.has r.src.para r.src.path = true) ∧
      (∃ c ∈ r.dst.cat, c.id = r.dst.act ∧ c.live r.dst.para r.dst.path = true) := by
  intro r hr
  exact Ref.ok_sound (List.all_eq_true.1 h r hr)

end NoLaw
