# PCR-005: resolved implications and the separate weighted argument

2 December 2026. Evidence review and mathematical derivation, not a numerical
experiment, a new Lean build, sequence design, or biological validation. The
import at Bioinformatics `512777e4b72a412e80af1dc1f6ea40bb820e3522`, the completed
[Lean reproduction](../PCR-005/proof-reproduction.json), and the single verified
LockedDesign archive run are preserved. The earlier [comparison](../../imports/bioinformatics/research/STAGE4_LITERATURE.md)
already recovered the 2026 full text on 9 October; repeating its assumption
table would not resolve the outstanding implication.

## Conclusion by claim

| Claim about the fixed three-helix family | Published implication and remaining argument |
|---|---|
| Existence of a unique **maximum-base-pair** design for the target | Covered by the 2024 conference characterization and its 2025 journal version. More strongly, the **actual frozen sequence** satisfies the 2025 Theorem 10 hypotheses, as derived below. This is prior-art overlap, not a novelty claim. |
| Uniqueness for the **frozen unequal stacking energies** | Requires a separate type-specific argument. We give a route using the published base-pair uniqueness plus the already-proved local stack classification, saturation and mixed-stack exclusion. The 2026 locked theorem cannot be applied to this sequence: a necessary key condition is false, for every family member. |
| Universal numerical lower bound of **0.93 kcal/mol** | Follows from those type-specific bounds and the frozen table, not from base-pair or stack-count uniqueness alone. The decisive additional mixed-stack inequality is identified and justified below; it is already proved in the imported Lean source. |
| **Attainment** at 0.93 kcal/mol | A separate elementary deletion witness supplies the upper bound on the gap. The published uniqueness statements do not supply this number or witness. Combining deletion with the lower bound yields the exact gap, as already formalized. |

## Primary evidence and chronology

- **2024 conference paper:** Boury, Bulteau and Ponty, WABI 2024,
  [DOI 10.4230/LIPIcs.WABI.2024.19](https://doi.org/10.4230/LIPIcs.WABI.2024.19),
  published 26 August 2024. Theorem 6, p.19:11, and Corollary 9, p.19:13,
  concern base-pair maximization, not weighted stacks.
- **2025 journal version:** Boury, Gardelle, Bulteau and Ponty,
  [DOI 10.1186/s13015-025-00278-6](https://doi.org/10.1186/s13015-025-00278-6),
  published 24 October 2025. Theorem 12 and Corollary 2, pp.18–19, give
  the corresponding target characterization. For the fixed sequence,
  the stronger applicable statement is Theorem 10, p.17:
  “m-separated sequences for T are designs for T.”
- **Separate 2026 stacking paper:** Boury, Bulteau and Ponty,
  [DOI 10.4230/LIPIcs.WABI.2026.12](https://doi.org/10.4230/LIPIcs.WABI.2026.12),
  published 27 August 2026. Definition 1 (p.12:6), Theorem 3 (p.12:8),
  Theorem 5 (p.12:8), and the weighted discussion (p.12:16) are distinct
  from the earlier base-pair results.

Fresh publisher PDF checksums, sizes and local extraction details are in the
[source receipt](evidence/milestone-20261202/pcr005-primary-sources.json).
The 2026 PDF matches the earlier recorded digest. PDFs and rendered pages
remain outside Git; source locators permit independent checking.

## 1. Apply published uniqueness to the actual sequence

Let the five integer parameters be `a,b,c,u,v >= 3`. The frozen sequence and
structure are the ones defined by `Stage4.seq` and `Stage4.target` in
[Model.lean](../../imports/bioinformatics/lean/Stage4/Model.lean):

`A^a C^b A^u G^(b+c) A^v C^c U^a`.

The target pairs the first/last arms as an outer AU helix of length `a`,
and contains a CG hairpin of length `b` and a GC hairpin of length `c`.
Only the two A blocks of lengths `u,v` remain unpaired. There are no
unpaired external or multiloop positions. Hence the largest loop degree is
three, neither forbidden motif occurs, and all helices have length at least
three. The 2024/2025 target-existence result therefore applies. It does not
by itself identify this particular sequence.

For that stronger statement use the journal's explicit sequence convention
on **p.15**, which maps GC to black, CG to white and AU/UA to gray.
There is a source discrepancy: the **p.4** mapping bullets print CG for
both black and white. P.15, Fig.4 on p.5, and the 2024 mapping on p.19:5
agree on GC versus CG. This derivation uses the p.15 definition immediately
preceding Theorem 10; the p.4 discrepancy is retained rather than silently
corrected. Human scientific review should confirm this interpretation before
external publication.

The induced coloring is proper. At an internal AU stack, the parent complement
and child are the two permitted gray entries, with the same AU orientation.
At a CG or GC stack, the complement of the parent and its child are opposite
colors. At the branch, the parent's complement is gray and the two children
are white and black, each occurring once. At the hairpin ends only colorless
leaves are attached. The virtual Root is colorless and has exactly one gray
child. These are all node types in this target. The sequence orientation
condition for adjacent gray nodes is satisfied; no gray siblings occur.

By Definition 3, p.6, the level counts black minus white along the ancestors
from `parent(node)` to Root, excluding the node itself. Consequently:

- every gray AU node has level `0`;
- each leaf in the first loop has level `-b`;
- each leaf in the second loop has level `+c`.

Choose the modulus `m=b+c+1`. Both leaf levels are nonzero modulo `m`:
`-b mod m = c+1`, while `c mod m = c`. All unpaired letters are A.
Thus the fixed sequence is m-separated, and Theorem 10 makes the target its
unique maximum-base-pair fold. This proves an implication for every parameter
tuple, not just a grid. It does **not** say this same coloring is always
2-separated; target 2-separability may use another coloring.

The paper's competitor model allows GU and has default span zero. Restricting
that competitor set to WC pairs with three enclosed positions preserves
uniqueness because our target remains admissible. These two model differences
are therefore harmless for this base-pair implication.

## 2. Resolve the 2026 direct-application question

Theorem 3 requires a 2D-locked sequence. Definition 1 condition 3 requires
both specified intervals around every region's key to contain a G or U.
Our outer left region is `A^a`, with neither letter. Both C-only regions
likewise fail. **No key choice can repair this**, for any permitted lengths.
The actual sequence is therefore not locked or 2D-locked. This is a proved
hypothesis failure, stronger than merely noting different assumptions.

Theorem 5 constructs another sequence, with the displayed length threshold
`ceil(log_3.56(3)+6.2)=8` at degree three; Lemma 8 uses an inclusive threshold,
whereas Theorem 5 says “above”. Neither wording covers the full family from
length three. Even in the long-helix subfamily the algorithm's output need
not equal our sequence; its locked output cannot equal ours. The p.16
weighted discussion concerns that algorithm. It must be credited, but it
does not remove this failure or state our exact 93-unit gap. We do not infer
novelty or falsity of the publication's weighted claim from this failure.

**The isolated-pair difference can be discharged separately.** For any
admissible project fold `F`, delete all pairs belonging to no stack, producing
`P(F)`. An original stack retains both its pairs, since both belonged to that
stack; deletion cannot create new pairs or stacks. Thus the entire stack set,
and any sum of stack energies, is unchanged. Every remaining pair belongs
to its original retained stack, so one simultaneous deletion suffices.
Matching, noncrossing and the original span restriction persist under deletion.
If `P(F)=T`, any extra pair of `F` would have to join two positions unpaired
in `T`; all such positions are A, so no compatible extra pair exists.
Therefore `F != T` implies `P(F) != T`. A uniqueness or gap theorem for the
same sequence/weights on no-isolated competitors would transfer to the
project's full competitor domain. This bridge is proved here in prose,
not added to the Lean formalization; it does not make the false locked
hypothesis true.

## 3. What the numerical lower bound needs

Write `x=countAU`, `y=countGC` and `z=countMixed`, in the definitions of
[Counts.lean](../../imports/bioinformatics/lean/Stage4/Counts.lean). The
existing classification and finite-sum proof establish

`E(F) = -93*x -326*y -208*z`,

`x <= a-1`, `y <= b+c-2`, `z in {0,1}`, and

`z=1 ==> y <= c-1`.

These are statements about *this sequence and admissible folds*, not generic
consequences of pair or stack counts. In particular the full table contains
other energies; [Classification.lean](../../imports/bioinformatics/lean/Stage4/Classification.lean)
proves that only these three types can occur here.

The narrow nontrivial tradeoff is `z=1 ==> countLeftGC=0`, in
[Bounds.lean](../../imports/bioinformatics/lean/Stage4/Bounds.lean), theorem
`mixed_countLeftGC_zero`. Its structural source is `mixed_excludes_left_C`:
the only possible mixed stack has outer pair `(i,j)` with
`i=a+b+u-1` and `j=a+2b+2c+u+v` (zero-based). Every left-block C index `r`
lies before `i`; its only possible partner G index `s` lies strictly between
`i` and `j`. Pair `(r,s)` would cross `(i,j)`. Thus no left C can pair;
in particular its `b-1` potential GC-stack edges are all lost. This is the
smallest consequential structural implication that pair-count uniqueness
alone does not provide. It has a separate completed proof in the snapshot.

The published uniqueness result can also supply a shorter **prose** route
for saturation reconstruction. If `x=a-1` and `y=b+c-2`, each U-block edge
and each edge in both C blocks is occupied by a stack, by the saturation
lemmas in Bounds. All `a` U positions and all `b+c` C positions are paired.
Every WC pair contains exactly one of these U/C positions, so the fold has
exactly `a+b+c` pairs, the target's count. The published exact-sequence
base-pair uniqueness then forces `F=T`. The existing Lean proof instead
supplies its own full reconstruction and does not depend on this literature
application. No theorem dependency or axiom has been changed.

For a distinct fold the weighted difference is

`D = E(F)-E(T) = 93*(a-1-x) + 326*(b+c-2-y) - 208*z`.

If `z=0`, at least one nonnegative integer deficit is positive, by the
saturation reconstruction above; therefore `D>=93`. If `z=1`, the mixed
bound gives `D>=326*(b-1)-208>=444`, since `b>=3`. Hence every distinct
admissible fold has `D>=93`, and weighted uniqueness follows as a corollary.
This explicitly separates the published combinatorial uniqueness from the
additional frozen-model classification and crossing argument.

There is **no remaining correctness gap in the imported final theorem**.
The outstanding literature-only implication, if pursued, is whether an
existing published separation argument already supplies this exact
mixed-stack crossing lemma and energy classification. A source passage
proving them for the fixed construction, or a checked reduction deriving
them without importing the local weighted lemma, would settle that narrower
question. An assumption table, a finite search, or the p.16 qualitative
weighted sentence would not. No broader priority claim is made.

## 4. Attainment is a distinct argument

Delete only the outermost target pair. The remaining outer helix has length
`a-1>=2`; matching, noncrossing and span remain valid. Exactly one AA/UU
stack is removed and no new stack is introduced. Its frozen contribution
was `-93`, so the new fold's energy is `E(T)+93`. It is distinct and
admissible. This proves the upper bound on the best-alternative gap
independently of optimality; Section 3 supplies the matching lower bound.

The precise formal witnesses are `deleteOutermost_admissible` and
`deleteOutermost_distinct` in Model.lean, `deleteOutermost_energy` in
[Energy.lean](../../imports/bioinformatics/lean/Stage4/Energy.lean), and
`gap_lower_bound`, `unique_minimum`, `exact_gap` in
[Final.lean](../../imports/bioinformatics/lean/Stage4/Final.lean). The number
is exact for integer hundredths of kcal/mol in the frozen model, not an
experimental estimate with biological uncertainty.

## Preserved controls and next permissible work

No new folding job or archived reproduction was run. Any proposed follow-on
verification protocol must pin the existing unique case
`separated_gc_grid.json`, `rows[0]`, parameters `(3,3,3,3,3)`, target energy
`-1490`, unique optimum and gap `93`; and the original-construction tied case
`counterexample.json`, parameters `(3,3,3,4,3)`, two displayed folds at `-1024`,
gap `0` (the retained exhaustive receipt reports three optima). These are
historical synthetic controls under the same frozen model. A verifier must
reject a uniqueness claim on the tie, not merely accept the next distinct
energy level as a uniqueness test.

Independent review of the derivations above can proceed within the present
mandate. A new numerical or held-out protocol, changed energy model, or new
formalization project needs the standing review gate. There is no licensed
or scientifically eligible PDAC endpoint attached to this family, and no
therapeutic implication. Human scientific review remains required for any
external mathematical or scientific publication.
