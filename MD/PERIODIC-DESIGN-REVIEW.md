# Review of PERIODIC-DESIGN.md

Reviewed on 2026-11-01 against the code at commit c0d3648 and against gemmi 0.7.5 in the
`era` environment (the CIF cases below were run, not assumed). Section numbers refer to
PERIODIC-DESIGN.md.

**Verdict.** The shape of the proposal is sound: a scene built in the logic layer, one
viewer for molecules and crystals, QtQuick3D rather than VTK, gemmi for CIF. Four points
would give wrong pictures or wrong text if implemented as written (section 1 below), and
a number of cases are not covered (section 2). Section 3 lists small inconsistencies.

## 1. Errors to fix before implementing

### 1.1 `Cell` must store the lattice vectors, not only a, b, c, α, β, γ (3.1)

Extended XYZ `Lattice="ax ay az bx by bz cx cy cz"` gives arbitrary vectors in whatever
orientation ASE wrote them. Rebuilding the vectors in the standard setting from the six
parameters silently rotates the cell edges away from the Cartesian atoms, so the drawn
cell no longer contains the drawn atoms. Store the 3×3 matrix and derive the parameters
from it; `fractional()` uses the inverse of the stored matrix.

CIF is safe either way: gemmi's `cell.orthogonalize` puts a along x and b in the xy plane
(checked: `UnitCell(5, 6, 7, 80, 85, 95).orth.mat` is upper triangular), which is the
convention 3.1 assumes.

### 1.2 Boundary atoms with `repeat` > 1 produce duplicate atoms (3.3)

Applying "a fractional coordinate within 1e-3 of 0 is also drawn at 1" per cell puts the
boundary image of cell (0,0,0) on top of the real atom of cell (1,0,0). The result is
coincident atoms and, because `find_bonds` compares distances, zero-length bonds between
them. The rule must apply to the outer faces of the whole block, in block fractional units
(fa / na etc.), not per cell.

Consequence for section 8: "repeat 2×1×1 doubles the atoms" holds only with
`boundary_atoms=False`. State that in the test.

### 1.3 The boundary rule must wrap, or test both 0 and 1 (3.3, 8)

gemmi's `get_all_unit_cell_sites()` does not wrap coordinates into [0, 1). For NaCl it
returns

```
Na1 (0, 0, 0)  (0, 0.5, 0.5)  (0.5, 0, 0.5)  (0.5, 0.5, 0)
Cl1 (0.5, 0.5, 0.5)  (0.5, 1, 1)  (1, 0.5, 1)  (1, 1, 0.5)
```

With the doc's "within 1e-3 of 0" test the three face-centred Cl atoms get no images at
all. Wrap to [0, 1) at load time (the atom list sent to an engine should be wrapped
anyway) and then treat 0 and 1 symmetrically in `build_scene`.

The test "NaCl with boundary atoms (27 corner images of Na1 at (0,0,0))" is wrong as
written: an atom at a corner has 8 images. 27 is the total scene atom count for NaCl with
boundary atoms (Na: 8 + 3×2 = 14, Cl: 1 + 3×4 = 13), which is the useful assertion.

### 1.4 The formula examples contradict the existing `formula` property (3.1, 5.2, 5.8)

`Sample.formula` (`logic/sample.py`) builds a Hill formula, so the NaCl cell content gives
`Cl4Na4`, and `_relay_sample` in `py_backend.py` would show `Cl4Na4, 8 atoms` in the
status bar, not `NaCl, 8 atoms`. The summary line would read `NaCl.cif · Cl4Na4 · 8 atoms`.
Decide: a reduced (empirical) formula for crystals, or keep the cell formula and correct
the examples. Also, gemmi returns the symbol as `F m -3 m` with spaces; `Fm-3m` needs a
formatting step, and a symop-only CIF returns an empty symbol (see 2.3).

## 2. Gaps in coverage

### 2.1 `sceneChanged` is not tied to `atomsChanged` (3.4)

`sceneAtoms` carries `fixed`, but `sceneChanged` is emitted only on load and when a view
setting changes. Ticking *Fix* in the Atoms table would not update the viewer (today the
Canvas repaints on `atomsChanged` through `sampleAtoms`). Emit `sceneChanged` on
`atomsChanged` too.

Also, five properties (`sceneAtoms`, `sceneBonds`, `cellEdges`, `sceneCentre`,
`sceneExtent`) each "rebuilt lazily in the getter, as `bonds` is today" means five
`build_scene` calls per change. Cache the `Scene` on the proxy and invalidate it in the
same places `sceneChanged` is emitted.

### 2.2 The Method part cannot know the sample is periodic (5.8, 6)

`Backends/Py/method.py` holds no reference to the sample, and POC1 rule 4 says cross-part
relays live in `PyBackend`, never between proxies. The doc lists `canRun` and
`cannotRunReason` under `method.py` but `py_backend.py` is missing from the file list in
section 6. The same relay is needed for the k-point grid (5.7), which derives from `Cell`.
Add `py_backend.py` to section 6 with: `_relay_sample` also passes `periodic` (and the
cell) to the Method part.

Defence in depth: `OrcaAdapter.input_text` should raise `ValueError('ORCA runs molecules
only; this sample is periodic.')` for a periodic sample, so a run started without the GUI
gate fails with a message, the way `'No calculation is selected.'` does in `Job.run`.

### 2.3 CIF cases the reader section does not mention (3.2)

Checked with gemmi 0.7.5:

* **Partial occupancy / disorder.** Two sites at the same position with occupancy 0.5
  (Na, K) are both kept by `get_all_unit_cell_sites`, so the engine would receive two
  atoms on one position. Reject with `'The file has partially occupied sites.'` or warn
  and keep the majority species. The design should say which.
* **Missing hydrogens.** Common in CIFs. The electron count, and so the multiplicity, and
  the bond picture are silently wrong. Not fixable automatically; at least the summary or
  an error dialog should not pretend the structure is complete. Worth a line in 5.4.
* **Symop-only files.** A CIF with `_space_group_symop_operation_xyz` and no
  Hermann–Mauguin symbol expands correctly (8 atoms for NaCl) but `spacegroup_hm` is
  empty. `SmallStructure.determine_and_set_spacegroup` can fill the symbol from the
  operations. Note that `find_spacegroup` does not exist on `SmallStructure` in this
  version.
* **No cell.** gemmi returns a 1 Å cube; the reader must test `cell.is_crystal()` to raise
  `'The file has no unit cell.'`.
* **Oxidation-state type symbols** (`Na+`, `Cl-`) are handled: `site.element.name` is the
  bare symbol. No action needed, but say the element comes from `site.element`, not from
  the label or `type_symbol`.

### 2.4 Extended XYZ should honour `pbc` (3.2)

ASE writes `Lattice=` for any structure that has a cell, including a molecule in a box
with `pbc="F F F"`. Treating every `Lattice=` as a crystal makes such files periodic by
accident. Rule: periodic only when `Lattice=` is present and `pbc` is absent or all `T`.
Partially periodic systems (slabs) are out of scope; state it.

### 2.5 The k-point formula needs its convention stated (5.7)

CASTEP's `kpoint_mp_spacing` compares against reciprocal lattice vectors *without* the 2π
factor. With |b_i| = 1/a for a cubic cell, 0.1 Å⁻¹ gives NaCl (a = 5.64 Å) a 2×2×2 grid.
With the 2π convention (VASP `KSPACING`) the same number gives 12×12×12. The doc's
`n_i = ceil(|b_i| / spacing)` is right only once "b_i without 2π" is written down, and the
unit label in the GUI should say so.

### 2.6 The measurement gap (10) is worth fixing now, not later

A wrong Na–Cl distance in a crystal viewer is worse than none. Two options:

1. Make selection entries `(atom, image)` pairs from the start. `selectAtom(index, mode)`
   would have to change signature later anyway, so doing it now avoids a second QML pass.
   The tables pass image `(0, 0, 0)`; the readout uses the scene position of each entry.
2. Cheaper: suppress `selectionMeasurement` when `periodic` is true, with the hint
   `measurements in crystals not available yet`.

Either is fine; leaving a knowingly wrong number on screen is not.

### 2.7 Dependencies

The repository declares no dependencies (no `pyproject.toml`, `setup.cfg` or
`environment.yml`; the README has no install line), and gemmi is not pulled in by
EasyApp. Import gemmi lazily inside `read_cif` so XYZ loading keeps working without it,
and raise `'Reading CIF needs the gemmi package.'` as a load error otherwise. Add gemmi
wherever dependencies end up being declared.

### 2.8 Project persistence

FILE_LOAD_DONE.md already records that the loaded structure is not saved with the
project. The cell and the view settings (`viewRepeat`, `viewBoundaryAtoms`,
`coordinates`) join that list. One sentence in section 10 would make the gap explicit.

## 3. Smaller inconsistencies

* Section 4's opening says the viewer reads `sampleSceneAtoms`, `sampleSceneBonds`,
  `sampleCellEdges`, `sampleSelectedAtoms` "and nothing else", but its own tree uses
  `sampleSceneCentre`, `sampleSceneExtent`, and the bottom line needs `sampleSummary`
  (for `resetView` on source change), `sampleSelectionText` and
  `sampleSelectionMeasurement`.
* Step 1 (section 7) calls the interim Canvas change "two lines". The Canvas keys
  selection (`view.selected.includes(p.index)`) and picking (`sampleSelectAtom(index, …)`)
  on the array index, which no longer equals the atom index once images exist. Three
  places need `sceneAtom.atom`.
* "Three cell shapes" in section 6 is two: rock salt and diamond are both cubic. Add a
  monoclinic or triclinic example, since non-orthogonal cell edges are the main fix over
  the EasyDiffractionBeta file and no bundled example would exercise it.
* `atoms` gaining `fx, fy, fz` "absent for a molecule" (3.4) makes
  `atom.fx.toFixed(4)` throw in the table delegate if the column switch and the data ever
  disagree. Always include the keys, or guard the delegate.
* `viewRepeat` is capped at 4 per axis "for that reason" (4), but 4×4×4 of a 200-atom
  cell is 12 800 scene atoms, far above the ~2000 the same paragraph gives as the limit.
  Cap on the total scene atom count instead, or lower the per-axis cap.
* Viewer details worth a line each in section 4: the selection ring sphere must be
  `pickable: false` or clicks hit the ring; right-drag pan needs `Qt.RightButton` in
  `acceptedButtons`; overlay labels placed with `mapFrom3DScene` are not occluded by atoms
  in front of them, unlike the Canvas today, which paints labels in depth order.
* `Vec` (3.1, 3.3) is used but never defined.
* `Cell.space_group` defaults to `'P 1'` while `read_cif` may yield `''` (2.3); pick one.

## 4. Not verified

* The claims about EasyDiffractionBeta's `StructureViewTab.qml` and `Logic/Model.py`
  (section 1): the file is not installed here.
* QtQuick3D together with a `WebEngineView` in one window. EasyQM uses no WebEngine
  component today (`StickSpectrum` is a Canvas), so there is no conflict now; if the
  Plotly charts from EasyApp are added later, check that both render under the same RHI
  backend.

Everything else that the doc states about EasyApp, QtQuick3D availability in `era` and
the gemmi API matched what could be checked.
