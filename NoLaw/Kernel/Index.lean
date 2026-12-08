import Lean
import NoLaw.Kernel.Basic

/-!
# Indexes checked against the declarations

A catalogue bucket (`List Act`) and an act's list of articles (`List Art`) are written out by the generator, so that
the kernel can find an entry by position. Here they are checked against the declarations themselves:

    #index_complete NoLaw.S.lege_2003.cat : NoLaw.Act under NoLaw.S.lege_2003

fails unless the list is made of exactly the constants of that type declared under that namespace, each
once (wherever they are declared: a bucket's acts are written in several modules). Leaving an act or an article out of its index (to make a "does not exist" fault provable), adding one twice or
adding one from elsewhere fails the build.
-/

open Lean Elab Command

namespace NoLaw.Index

/-- The constants a list value is made of: `[a, b, ...]`, `l₁ ++ l₂`, list-valued constants unfolded. -/
partial def elems (env : Environment) (e : Expr) (acc : Array Name) : Except String (Array Name) := do
  let e := e.consumeMData
  match e.getAppFnArgs with
  | (``List.cons, #[_, h, t]) =>
    match h.consumeMData with
    | .const n _ => elems env t (acc.push n)
    | h' => throw s!"element is not a declaration: {h'}"
  | (``List.nil, #[_]) => pure acc
  | (``NoLaw.Act.mk, #[_, _, _, arts]) => elems env arts acc
  | (``HAppend.hAppend, #[_, _, _, _, a, b]) => do
    let acc ← elems env a acc
    elems env b acc
  | (``List.append, #[_, a, b]) => do
    let acc ← elems env a acc
    elems env b acc
  | _ =>
    match e with
    | .letE _ _ v b _ => elems env (b.instantiate1 v) acc   -- long list literals elaborate to `have` blocks
    | .const n _ =>
      match env.find? n with
      | some (.defnInfo d) => elems env d.value acc
      | _ => throw s!"not a list definition: {n}"
    | _ => throw s!"not a list: {e}"

syntax (name := indexComplete) "#index_complete " ident " : " ident " under " ident : command

@[command_elab indexComplete] def elabIndexComplete : CommandElab := fun stx => do
  let lname := stx[1].getId
  let ty := stx[3].getId
  let ns := stx[5].getId
  let env ← getEnv
  let some ci := env.find? lname | throwError "#index_complete: unknown list {lname}"
  let some v := ci.value? | throwError "#index_complete: {lname} has no value"
  let got ← match elems env v #[] with
    | .ok xs => pure xs
    | .error msg => throwError "#index_complete: {lname}: {msg}"
  let want := env.constants.fold (init := (#[] : Array Name)) fun acc n c =>
    if ns.isPrefixOf n && c.type == mkConst ty then acc.push n else acc
  let gotSet := got.foldl (fun (s : NameSet) n => s.insert n) {}
  let wantSet := want.foldl (fun (s : NameSet) n => s.insert n) {}
  if gotSet.size != got.size then
    throwError "#index_complete: {lname} lists a declaration twice"
  for n in got do
    unless wantSet.contains n do
      throwError "#index_complete: {lname} lists {n}, which is not a {ty} declared under {ns}"
  for n in want do
    unless gotSet.contains n do
      throwError "#index_complete: {lname} leaves out {n}"

end NoLaw.Index
