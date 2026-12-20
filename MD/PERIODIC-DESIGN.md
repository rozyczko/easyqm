# EasyQuantum — periodic structures and one viewer for both

Status: implemented (section 11 lists where the code differs from this text). Follows POC1.md and FILE_LOAD_DONE.md; the rules of
GENERAL_DESIGN.md section 4 and POC1.md section 2 apply unchanged. Decisions 2 to 5 of
section 9 were confirmed in review; the renderer choice (section 2) is the revised one after
looking at the EasyDiffractionBeta viewer and at MoleditPy. The findings of
PERIODIC-DESIGN-REVIEW.md are incorporated (gemmi cases re-run, all reproduced).

The question answered here: how does EasyQM show a crystal, and can the same viewer show a
molecule and a crystal? Short answer: yes, if the viewer draws a *scene* built in the logic
layer rather than the raw atom list. A molecule is a scene with no cell; a crystal is a
scene with cell edges, boundary atoms and, when asked, a display supercell. The viewer does
not know the difference. The second part of the proposal is which renderer draws that
scene: the temporary Canvas, or the QtQuick3D viewer that PoC1 deferred.

## 1. What can be reused

Checked in the `era` environment (EasyApplication 0.9.1, PySide6 6.8.3):

* **EasyApp has no structure viewer.** `EasyApp/Gui/Charts` holds Plotly charts in a
  `WebEngineView` (`Plotly1dLine`, `Plotly2dHeatmap`, `Plotly3dScatter`, `Plotly3dSurface`),
  and the HTML under `EasyApp/Gui/Html`. Nothing there draws atoms, bonds or cells.
  `Plotly3dScatter` could show atoms as markers, but has no bonds, no picking of our own and
  no cell, so it is not a viewer, only a plot.
* **The EasyDiffractionBeta viewer is a QtQuick3D scene we can start from.**
  `easyDiffractionApp/Gui/Components/Pages/Model/MainContent/StructureViewTab.qml`
  (BSD-3-Clause, 481 lines, not installed here, fetched from GitHub) is a `View3D` with an
  `OrthographicCamera`, one `DirectionalLight`, the unit cell as 12 `#Cylinder` models,
  a/b/c axes as cylinders with `#Cone` tips (red, green, blue), atoms as `#Sphere` models
  from a `Repeater3D` over a Python list `[{x, y, z, diameter, color}]`, drag rotation with
  `Node.rotate`, zoom by a scale coefficient, and view-along-a/b/c buttons. What it lacks for
  EasyQM: the cell is drawn from the three *lengths* only, as a rectangular box, so
  non-orthogonal cells are wrong; there are no bonds, no picking, no labels, no selection
  and no molecule case (the scale is derived from the cell). Its Python side
  (`Logic/Model.py`, `setCurrentModelStructViewAtomsModel`) expands symmetry with CrysPy and
  duplicates atoms with an exact fractional coordinate of 0 to 1 (the boundary-atom rule
  of 3.3, which here uses a tolerance). It also carries a start-up timer that nudges the
  width to fix the orthographic scale (a `NEED FIX` comment) and auto-saves a PNG of the
  view into the project. Imports are `EasyApp.Gui.*` and `Globals.Proxies`, so it is a
  template to adapt, not a file to drop in.
* **MoleditPy (python_molecular_editor) cannot be embedded.** It is a PySide6 *widgets*
  application: the 3D view is a pyvistaqt `QtInteractor`, a `QWidget` running VTK, inside
  a `QMainWindow`; RDKit builds and optimises the molecules. EasyApp is a QML application
  (`ApplicationWindow` is a `QQuickWindow`), and a `QWidget` cannot be placed inside a QML
  item tree, only the other way round, so the viewer would have to be a separate top-level
  window. It has no unit-cell support, and it is LGPL-3.0/GPL-3.0, which rules out copying
  its code into a BSD-3 project. None of VTK, PyVista or RDKit is installed in `era`. What
  is worth taking from it is the look: smooth-shaded spheres, specular highlights, MSAA,
  which `PrincipledMaterial` and `SceneEnvironment.antialiasingMode: MSAA` give in
  QtQuick3D.
* **QtQuick3D is installed and loads.** `import QtQuick3D` and `QtQuick3D.Helpers`
  (`OrbitCameraController`, `AxisHelper`) load in a `QQuickView` from the `era` environment
  (status `Ready`, no errors). The offscreen platform renders it blank, which matters for
  tests (section 8), not for the app.
* **gemmi 0.7.5 is installed.** It reads CIF: unit cell, Hermann–Mauguin symbol, sites with
  fractional coordinates, and `get_all_unit_cell_sites()` expands the symmetry. Checked on
  an NaCl block: cell 5.64 Å cubic, `F m -3 m` (No. 225, 192 operations), 2 sites → 8 atoms.
  ASE, pymatgen and spglib are not installed.

So "reuse one from EasyApp" is not possible as such; what is reusable is the pattern
(`WebEngineView` + HTML + `runJavaScript`) if a web viewer is chosen.

## 2. Renderer: the choice to make

| | A. QtQuick3D, starting from EasyDiffractionBeta's `StructureViewTab.qml` | B. VTK / PyVista as in MoleditPy | C. WebEngine + 3Dmol.js / NGL | D. Keep the Canvas |
|---|---|---|---|---|
| Fits the app | QML, same framework and style, BSD-3 | `QWidget`; cannot live inside the QML window; LGPL/GPL | QML ↔ JavaScript bridge, a JS library to vendor | QML |
| Dependencies | none new | vtk, pyvista, pyvistaqt (+ rdkit for editing) | WebEngine (already shipped by EasyApp charts) | none |
| Unit cell, any shape | 12 edges from the lattice vectors (the Beta file does lengths only; fixed by using vectors) | VTK lines | 3Dmol `addUnitCell` | lines from the scene |
| Boundary atoms, supercell | from the scene (3.3) | from the scene | `replicateUnitCell` | from the scene |
| Bonds | cylinders between scene atoms (not in the Beta file) | VTK tubes | library | lines (exists) |
| Picking | `View3D.pick(x, y)`, property on the hit `Model` | VTK picker | library callbacks relayed over `WebChannel` | disc test (exists) |
| Labels | `Item` overlay via `mapFrom3DScene` | VTK labels | library | Canvas text |
| Mode animation | positions per frame | per frame | `addFrames` | per frame |
| Look | `PrincipledMaterial`, MSAA, two lights: close to VTK | the prettiest out of the box | good | flat discs |
| Thousands of atoms | `Instancing` above a few thousand `Model`s | fine | fine | slow |
| Risk | needs an RHI backend; blank offscreen; the Beta file's orthographic-scale hack | a second window and a second toolkit | two languages to debug | stays a sketch |

**Recommendation: A.** The EasyDiffractionBeta file is the proof that a QtQuick3D cell
viewer works inside EasyApp; it is BSD-3 and already draws the cell, the axes and the
atoms the way the mock-up wants. What it does not do, non-orthogonal cells, bonds,
picking, labels, selection and the molecule case, is what the scene model in section 3
and the rewrite in section 4 add. It is "1c built on 1a". B is out for a structural
reason, not a cosmetic one: EasyApp is a QML window and a VTK `QWidget` cannot be a child
of it; the look it gives is reachable in QtQuick3D with materials and lights. C stays the
fallback if QtQuick3D turns out to be unusable on a target machine (no RHI backend), and D
is dropped once A works.

The scene model (section 3) comes first in every case and is tested without a renderer.

## 3. Logic layer

### 3.1 `logic/sample.py`: a cell

```python
Vec = tuple[float, float, float]      # in logic/geometry.py, next to distance()

@dataclass
class Cell:
    vectors: tuple[Vec, Vec, Vec]         # Å, as read: the stored truth
    space_group: str = ''                 # short symbol, 'Fm-3m'; '' when unknown

    a, b, c -> float                      # Å, derived from vectors
    alpha, beta, gamma -> float           # degrees, derived
    volume -> float                       # Å³
    reciprocal -> tuple[Vec, Vec, Vec]    # Å⁻¹, without the 2π factor (5.7)
    fractional(x, y, z) -> Vec            # Cartesian Å -> fractional, inverse of the stored matrix
    cartesian(fa, fb, fc) -> Vec

    @classmethod from_parameters(a, b, c, alpha, beta, gamma, space_group='') -> Cell
                                          # a along x, b in the xy plane (gemmi's convention)

class Sample:
    cell: Optional[Cell] = None           # None for a molecule
    periodic -> bool                      # property: cell is not None (replaces the flag)
    site_count: int = 0                   # asymmetric-unit sites the atoms were expanded from
```

**The vectors are stored, not the six parameters.** Extended XYZ gives vectors in whatever
orientation the writer used; rebuilding them from a, b, c, α, β, γ would rotate the cell
away from the Cartesian atoms. A CIF gives parameters, and `from_parameters` builds the
vectors in the same setting gemmi's `cell.orthogonalize` uses (checked: upper-triangular
`orth.mat`), so CIF atoms and CIF cell agree.

Atoms stay Cartesian in Å, as now: `geometry.py`, `find_bonds`, the ORCA writer and the
measurement readout all work on Cartesian coordinates, and fractional ones are derived with
`cell.fractional`. The proxy gives both to QML (3.4).

`periodic` becomes a derived property instead of a stored flag, so the two cannot disagree.
`Sample.reset` sets `cell = None`; `load_xyz` keeps a cell only when the file has one (3.2).

**Symmetry is expanded at load time.** The atom list holds the full cell content (P1), the
way the engines want it and the way every table and the viewer already consume it. Keeping
an asymmetric unit with symmetry operations is a later, larger change (needs a symmetry
library) and nothing in PoC1 needs it.

**Atoms are wrapped into the cell at load.** gemmi's `get_all_unit_cell_sites()` does not
wrap: for NaCl it returns Cl at (0.5, 1, 1), (1, 0.5, 1), (1, 1, 0.5). Every periodic
reader therefore wraps fractional coordinates to [0, 1), with a tolerance of 1e-6 so that
0.9999999 becomes 0, and stores the wrapped Cartesian positions. The atoms an engine
receives are then inside the cell, and `build_scene` only has to look for coordinates at 0.
Molecular crystals are drawn as the wrapped fragments; completing molecules across the
cell boundary is a later display option (section 10).

**Formula.** For a crystal the cell content is reduced by the greatest common divisor of
the element counts, keeping the existing Hill order: NaCl's 8 atoms give `ClNa`, and the
divisor is shown as Z. `formula` stays the full content for a molecule. The summary line
reads `NaCl.cif · ClNa · Z = 4 · 8 atoms · Fm-3m` and the status bar `ClNa, 8 atoms`
(`_relay_sample` unchanged). Z here is the number of formula units in the cell as read,
which equals the CIF `_cell_formula_units_Z` for ordinary files; the file's own value is
not read.

### 3.2 Readers: CIF and extended XYZ first

| Format | How | Gives a cell |
|---|---|---|
| `.xyz` | existing `read_xyz`; also parse `Lattice="ax ay az bx by bz cx cy cz"` and `pbc="T T T"` on the comment line (extended XYZ, what ASE writes) | when `Lattice=` is present and `pbc` is absent or all `T` |
| `.cif` | `read_cif(text)` on gemmi: `make_small_structure_from_block`, `get_all_unit_cell_sites()`, `cell.orthogonalize(site.fract)` | when `cell.is_crystal()` |
| POSCAR, CASTEP `.cell` | later, small readers like `read_xyz` | always |

**Extended XYZ.** ASE writes `Lattice=` for any structure with a cell, a molecule in a box
with `pbc="F F F"` included. Such a file loads as a molecule (the lattice is ignored).
Partially periodic files (`pbc="T T F"`, slabs) are refused with `'Partially periodic
structures are not supported.'`; slabs are out of scope.

**CIF.** `read_cif(text) -> tuple[list[Atom], Cell]` sits next to `read_xyz` in
`logic/sample.py`, with the same error style. gemmi handles multi-block files; the first
block with atoms is taken, like the first XYZ frame. Cases, all checked with gemmi 0.7.5:

| Case | gemmi does | `read_cif` does |
|---|---|---|
| no cell | returns a 1 Å cube | `cell.is_crystal()` false → `'The file has no unit cell.'` |
| no atoms | no sites | `'The file has no atoms.'` |
| `type_symbol` `Na+`, `Cl-` | `site.element.name` is `Na`, `Cl` | element from `site.element`, never from the label or `type_symbol`; `X` (unknown) → `'Atom n: "…" is not an element.'` |
| H–M symbol present | `spacegroup_hm` = `'F m -3 m'` | stored as `find_spacegroup_by_name(...).short_name()` = `'Fm-3m'` |
| symmetry operations only | expands correctly, `spacegroup_hm` = `''` | `determine_and_set_spacegroup('S.H')`, then `spacegroup.short_name()`; `''` if that fails |
| partial occupancy (disorder) | keeps both sites at one position | refused: `'The file has partially occupied sites.'` An engine cannot run two atoms on one position, and choosing the majority species silently changes the chemistry. |
| missing hydrogens | nothing | nothing can tell; see 5.4 |

Labels: `element + number` in cell order, as for XYZ (`Na1` … `Na4`, `Cl5` … `Cl8`), so
expanded images of one CIF site get distinct labels; the CIF site label is kept in an
optional `site` field on `Atom` for the Cell table.

**gemmi is optional.** It is imported inside `read_cif`, so XYZ loading works without it;
when it is missing, the load error is `'Reading CIF needs the gemmi package.'`. The
repository declares no dependencies yet; gemmi is added wherever they end up being declared
(GENERAL_DESIGN.md's packaging step).

`Sample.load_xyz` is generalised to `Sample.load(path)` choosing the reader by suffix, and
the proxy slot becomes `loadStructure(path)` (`loadXyz` stays as an alias until the QML is
updated, then goes). The electronic-state reset is unchanged: charge 0, lowest multiplicity.

### 3.3 `logic/scene.py`: what the viewer draws (new)

```python
@dataclass
class SceneAtom:
    atom: int                     # index into sample.atoms: selection, tables, labels
    x: float; y: float; z: float  # Å, where it is drawn
    image: tuple[int, int, int] = (0, 0, 0)   # lattice translation; (0,0,0) is the atom itself

@dataclass
class Scene:
    atoms: list[SceneAtom]
    bonds: list[tuple[int, int]]            # indices into scene.atoms
    cell_edges: list[tuple[Vec, Vec]]       # 12 segments, or [] for a molecule
    centre: Vec                             # what the camera looks at
    extent: float                           # Å, for fit-to-view

def build_scene(sample, repeat=(1, 1, 1), boundary_atoms=True) -> Scene
```

* **Molecule:** one `SceneAtom` per atom, `bonds = find_bonds(atoms)`, no edges, centre at
  the centroid. Identical to what the Canvas draws today.
* **Crystal:** the atoms of the cell translated by every image `(i, j, k)` with
  `0 ≤ i < na`, `0 ≤ j < nb`, `0 ≤ k < nc`. With `boundary_atoms`, the rule is applied to
  the *outer faces of the whole block*, not per cell: an atom whose wrapped fractional
  coordinate along an axis is 0 (within 1e-3) is also drawn at the far face of the block
  along that axis, translated by `na`, `nb` or `nc` cells; on an edge or a corner this
  applies along two or three axes (4 or 8 copies). Applied per cell, the image of cell
  (0, 0, 0) would sit on the real atom of cell (1, 0, 0) and `find_bonds` would add a
  zero-length bond. Because atoms are wrapped at load (3.1), only 0 needs testing.
  Bonds are `find_bonds` over the scene atoms' Cartesian positions, so bonds to images and
  boundary atoms appear without a minimum-image rule, and a bond that would leave the
  drawn block is not drawn. Edges are the parallelepiped of the block. Centre is the block
  centre, extent from its corners.

`find_bonds` only needs objects with `element, x, y, z`, so it takes `SceneAtom`s joined
with their elements, or is refactored to take `(element, position)` pairs; either keeps one
bond rule for molecules, crystals and the Summary geometry table. O(N²) is fine for a few
hundred scene atoms; a cell-list version is a later change inside `find_bonds` only.

`repeat` and `boundary_atoms` are display settings, so they live in the Sample part (3.4),
not in the logic `Sample`: the structure sent to an engine never includes them.

### 3.4 Proxy: `Backends/Py/sample.py`

New or changed on `Sample(QObject)`:

| Property | Type | Notes |
|---|---|---|
| `periodic` | bool | now derived; `sampleChanged` |
| `cell` | QVariantMap | `{a, b, c, alpha, beta, gamma, volume, spaceGroup, vectors}`; empty map for a molecule |
| `siteCount` | int | for the summary line and the Cell table |
| `atoms` | QVariantList | adds `fx, fy, fz` (4 decimals; always present, 0 for a molecule, so a delegate never reads a missing key) |
| `sceneAtoms` | QVariantList | `[{atom, label, element, fixed, selected, x, y, z, image}]` from `build_scene`, joined with the atom; `sceneChanged` |
| `sceneBonds` | QVariantList | `[[i, j], …]` into `sceneAtoms` |
| `cellEdges` | QVariantList | `[[[x,y,z],[x,y,z]], …]` |
| `sceneCentre`, `sceneExtent` | QVariantList, float | for fit-to-view |
| `viewRepeat` | QVariantList | `[na, nb, nc]`, default `[1, 1, 1]`, each 1..4; `viewChanged` |
| `sceneAtomLimit` | int | 2000, constant; for the Display group's hint |
| `viewBoundaryAtoms` | bool | default true |
| `coordinates` | str | `'cartesian'` or `'fractional'` for the tables; default follows `periodic` on load |

Slots: `loadStructure(path)`, `setViewRepeat(na, nb, nc)`, `setViewBoundaryAtoms(bool)`,
`setCoordinates(str)`, `selectSceneAtom(sceneIndex, mode)`.

**One scene, cached.** The proxy keeps one `Scene` and builds it on first read; the five
scene properties read from it. The cache is dropped, and `sceneChanged` emitted, on load,
on a view-setting change, on `atomsChanged` (the *Fix* flag is drawn) and on
`selectionChanged` (the `selected` flag is drawn). Rebuilding on a selection change is
cheap only because the flags are joined in the getter: the cached part is the geometry
(`build_scene`), the joined part is a list comprehension.

`setViewRepeat` clamps each value to 1..4 and refuses a repeat whose scene would exceed
`sceneAtomLimit` atoms (cell atoms × na × nb × nc, before boundary atoms); the spin box
then snaps back and the Display group shows `At most 2000 atoms are drawn.` The limit is the
one in section 4, so a 200-atom cell can be shown 2 × 2 × 2 but not 3 × 3 × 3.

**Selection entries are `(atom, image)` pairs.** A crystal viewer that shows a wrong Na–Cl
distance is worse than none, so the selection carries the lattice image from the start:

* `selectAtom(index, mode)` is unchanged and used by the tables; it selects image
  `(0, 0, 0)`. `range` and `toggle` work as now on those entries.
* `selectSceneAtom(sceneIndex, mode)` is new and used by the viewer; the proxy looks up
  `(atom, image)` in the cached scene, so QML never builds image tuples. `only` and
  `toggle` as now; the viewer has no `range`.
* `selectedAtoms` stays the list of distinct atom indices, for the Atoms table highlight,
  auto-scroll and *Fix* on the selection, which are about atoms, not images.
* A scene atom is ringed when its own `(atom, image)` is selected. A table click selects
  image (0, 0, 0), which is always in the scene.
* `selectionMeasurement` uses each entry's position: the atom's Cartesian position plus
  `image · cell.vectors`. Two images of the same atom are allowed, so selecting Na1 and
  its image one cell along a gives `distance = 5.6400 Å`, the lattice parameter.
* `selectionText` labels an image with its translation when it is not (0, 0, 0):
  `Na1, Cl5 [1 0 0]`.
* For a molecule every image is (0, 0, 0), and behaviour is exactly as today.
* A repeat change keeps the selection; entries whose image is no longer drawn are not
  ringed but still measured, and *Clear selection* removes them.

`BackendWrapper.qml` relays each of these with the `sample` prefix, as the existing ones.

## 4. Viewer: `MainContent/StructureView.qml` on QtQuick3D

Same file, same toolbar, same bottom line; the Canvas goes. From the backend it reads the
scene (`sampleSceneAtoms`, `sampleSceneBonds`, `sampleCellEdges`, `sampleSceneCentre`,
`sampleSceneExtent`), `sampleSummary` to refit when another structure is loaded, and the
readout (`sampleSelectedAtoms`, `sampleSelectionText`, `sampleSelectionMeasurement`); it
calls `sampleSelectSceneAtom` and `sampleClearSelection`. The style, labels, select mode
and camera stay view state.

Taken from EasyDiffractionBeta's `StructureViewTab.qml` (with the BSD header kept):
the `View3D` with `importScene`, the orthographic camera looking at a rotatable scene
`Node`, the cell as `#Cylinder` models, the a/b/c axes as cylinder + `#Cone` in red, green
and blue with the small legend, atoms as `#Sphere` models from a `Repeater3D`, drag
rotation with `Node.rotate(dx, (0,1,0), Node.SceneSpace)`, and the view-along-a/b/c
buttons (added to our toolbar, enabled for crystals).

Changed: cell edges come from `sampleCellEdges` (lattice vectors, so any cell shape) instead
of the three lengths; positions are Cartesian Å from the scene, not fractional × length;
the scene is centred on `sampleSceneCentre` and fitted with `sampleSceneExtent`, so a
molecule needs no cell; bonds, labels, selection rings and picking are added; `#Sphere`
radius comes from `AtomStyle.radius` and colour from `AtomStyle.color`;
`DefaultMaterial` becomes `PrincipledMaterial` with a second fill light and MSAA for the
VTK-like look. Dropped: the `Globals.Proxies` bindings, the auto-saved PNG, and the
width-nudging timer that works around the orthographic scale, which is checked first: if
the scale is still wrong on first show with Qt 6.8, fit-to-view is called once from
`Component.onCompleted` through `Qt.callLater`, not with a timer.

```
Rectangle (view)
  View3D
    environment: SceneEnvironment { clearColor: mainContentBackground; antialiasingMode: MSAA }
    OrthographicCamera (default) | PerspectiveCamera  -- toolbar toggle, later
    DirectionalLight ×2 (key + fill)
    Node (scene root, rotated by the controller; positioned at -sceneCentre)
      Repeater3D (sampleSceneAtoms)  Model "#Sphere", scale from AtomStyle.radius, PrincipledMaterial baseColor AtomStyle.color,
                                     pickable: true, property int sceneIndex; selected -> accent ring (second, larger, translucent
                                     sphere, pickable: false so clicks reach the atom)
      Repeater3D (sampleSceneBonds)  Model "#Cylinder" at the midpoint, rotated onto the bond, hidden in spacefill
      Repeater3D (sampleCellEdges)   Model "#Cylinder", thin, grey; a, b, c from the origin in red, green, blue
    AxisHelper (QtQuick3D.Helpers) in a corner View3D sharing the rotation  -- the gizmo from the mock-up
  Repeater (labels)  Item + Label per scene atom placed with view3d.mapFrom3DScene(position), z-ordered by depth
  MouseArea  acceptedButtons: Qt.LeftButton | Qt.RightButton; left-drag rotates the scene root, right-drag pans,
             wheel zooms the camera; left click (< 4 px) -> view3d.pick(x, y).objectHit.sceneIndex
             -> sampleSelectSceneAtom(sceneIndex, mode); no hit -> sampleClearSelection()
```

Units: 1 Å = 100 scene units, so the built-in meshes (100 units) map to radius in Å by
scale.

Labels are 2D items over the 3D view, so unlike the Canvas today they are not hidden by
atoms in front of them; they are stacked by depth, so the nearest label is on top. This
is acceptable for small molecules and cells; the labels toggle starts off when the scene
has more than 100 atoms. Occluded labels (`Item2D` in the scene, or a pick test per label)
are a later refinement. Rotation stays on the scene root rather than `OrbitCameraController`, so the camera
code remains the few lines it is now and the labels follow the same transform.

Fit-to-view sets the orthographic `horizontalMagnification` from `sampleSceneExtent` and the view
size; it is called on `sceneChanged` when the source changed, as `resetView` is today.

Molecule or crystal makes no difference to this file. Atom count: `Repeater3D` with one
`Model` per atom is fine to about two thousand scene atoms, which is why the proxy caps the
scene at `sceneAtomLimit` (3.4). `Instancing` (one `Model` with an `InstanceList`) is the
documented path if larger scenes are wanted; the limit then goes up, nothing else changes.

Display toggles live in the sidebar *Display* group (5.5) and bind to the viewer through
`BackendWrapper` for the scene settings and through a small `Globals.ViewSettings`
singleton (or properties on the Sample page) for the viewer-only ones (style, labels, cell
visible, axes). Keeping the viewer-only ones in QML avoids a round trip for a repaint.

## 5. Sample tab when a periodic structure is loaded

Each element of the tab, and what changes:

### 5.1 Main tabs

`Viewer` as above. `Cell` tab enabled when `samplePeriodic`: a read-only table of the cell
parameters (a, b, c, α, β, γ, V), the three lattice vectors and the space group, plus the
site count. `Atoms` and `Bonds` tabs stay disabled (unchanged scope).

### 5.2 *Structure* group

* Load button: filter `Structure files (*.xyz *.cif)` first, then XYZ, CIF, All; error
  dialog unchanged.
* Source line: `NaCl.cif · ClNa · Z = 4 · 8 atoms · Fm-3m`, from `summary` (3.1).
* *Periodic* checkbox checked, read-only, label `crystal`. It stays read-only: periodicity
  comes from the file. Turning a molecule into a crystal by hand (add a box) is a separate
  feature, decision 3.

### 5.3 *Atoms* group

Columns switch with `coordinates`: `x (Å)  y (Å)  z (Å)` or `a  b  c` (fractional, 4
decimals). Footer `8 atoms · Fractional` or `· Cartesian · Å`. Everything else (select,
range, Fix on the selection, auto-scroll) is unchanged, because atom indices do not change.

### 5.4 *Electronic state* group

Unchanged: charge and multiplicity shown, disabled. A crystal from CIF gets charge 0 and
multiplicity from the electron count of the cell, like a molecule. (CASTEP takes charge and
spin the same way; a "spin polarised" switch is a Method matter.)

Many CIFs from X-ray diffraction have no hydrogen atoms. Nothing in the file says so, so
the electron count, the multiplicity and the bonds are those of the atoms as given. The
design does not guess; the Source line shows the formula, which is where a missing H is
visible, and the gap is listed in section 10.

### 5.5 *Unit cell* group (Basic controls)

Active when `samplePeriodic`: read-only fields a, b, c (Å), α, β, γ (°), volume (Å³) and
space group. For a molecule the group is collapsed with its content disabled (the mock-up's
"disabled" badge cannot be shown: `GroupBox` has no slot for it, as POC1 noted). On loading
a periodic file the group expands (`collapsed = false` in a `Connections` on
`sampleChanged`).

### 5.6 *Display* group

Now filled: **Show cell** (checkbox, viewer-only), **Boundary atoms** (checkbox →
`sampleSetViewBoundaryAtoms`), **Repeat** a × b × c (three `SpinBox`es 1..4 →
`sampleSetViewRepeat`), **Coordinates** Cartesian / Fractional (`ComboBox` →
`sampleSetCoordinates`), **Axes** (viewer-only). Cell, boundary atoms and repeat are
disabled for a molecule.

### 5.7 Extra controls

* **K-point grid**: moves to the Method page (decision 5, confirmed). The group is removed
  from the Sample *Extra controls* and added to the Method sidebar next to the SCF settings,
  active for a crystal: the Monkhorst–Pack grid derived from a k-point spacing,
  `n_i = max(1, ceil(|b_i| / spacing))`, with n₁ n₂ n₃ overridable. The convention is
  CASTEP's `kpoint_mp_spacing`: `b_i` are the reciprocal vectors *without* the 2π factor
  (`Cell.reciprocal`), so for cubic NaCl |b_i| = 1/5.64 Å⁻¹ and the default 0.1 Å⁻¹ gives
  2 × 2 × 2. The GUI label reads `Spacing (Å⁻¹, no 2π)`, because the same number in the 2π
  convention (VASP `KSPACING`) means a grid six times denser. Stored on a `KPoints` dataclass in
  `logic/method.py`; the `Method` part exposes it like the SCF fields. For a molecule the
  group is disabled with the hint `molecule`; ORCA ignores it.
* **Symmetry**: shows the space group as read from the file. Detection and tolerance need
  spglib, which is not installed; the field is read-only and the tolerance control stays
  disabled.
* **Supercell** (building a real supercell into the sample): stays disabled. The display
  repeat in 5.6 covers viewing; a physical supercell changes the atom list and is its own
  change.

### 5.8 Elsewhere

* **Status bar** sample text comes from `_relay_sample` as now: `NaCl, 8 atoms`.
* **Calculations**: the catalogue rows gain a note for periodic systems only where it
  matters: *Vibrational frequencies* → `Molecules only with ORCA` (phonons need CASTEP).
  The optimisation target *Positions and cell* is already in `OPTIMISATION_TARGETS` and
  becomes enabled for a crystal.
* **Method**: ORCA cannot run periodic systems. `EngineAdapter` gets a class attribute
  `systems = ('molecule',)`; the Method part exposes `canRun` and `cannotRunReason`
  (`'ORCA runs molecules only; this sample is periodic.'`), the Run button binds to them and
  the engine card shows the reason, as GENERAL_DESIGN.md 3.4 describes for greyed cards. A
  CASTEP adapter later sets `systems = ('molecule', 'crystal')` and writes `.cell` from
  `Cell` and the atoms; nothing else changes.
* **How the Method part learns about the sample.** `Backends/Py/method.py` holds no
  reference to the sample, and cross-part relays live in `PyBackend` (POC1 rule 4).
  `PyBackend._relay_sample` therefore also calls `method.setSampleCell(cell)` (`None` for a
  molecule), from which the Method part derives `canRun` and the k-point grid. It is the
  same relay that already sets the project's sample name.
* **Defence in depth.** `OrcaAdapter.input_text` raises `ValueError('ORCA runs molecules
  only; this sample is periodic.')` for a periodic sample, so a run started without the GUI
  gate (a test, a script) fails with that message, as `'No calculation is selected.'` does
  in `Job.run`.

## 6. Files

```
src/EasyQM/
  Backends/Py/
    logic/geometry.py         Vec
    logic/sample.py           Cell, Sample.cell / site_count, wrapping, reduced formula, load(), read_cif, Lattice=/pbc in read_xyz
    logic/scene.py            new: SceneAtom, Scene, build_scene
    logic/engines/base.py     EngineAdapter.systems
    logic/engines/orca.py     systems = ('molecule',); input_text refuses a periodic sample
    sample.py                 cell, siteCount, fx/fy/fz, scene* (cached), view*, coordinates, loadStructure,
                              (atom, image) selection, selectSceneAtom
    method.py                 setSampleCell, canRun, cannotRunReason
    py_backend.py             _relay_sample also passes the cell to the Method part
  Gui/
    Globals/BackendWrapper.qml            relays for the above
    Pages/Sample/Layout.qml               Cell tab enabled when periodic
    Pages/Sample/MainContent/StructureView.qml   QtQuick3D viewer (replaces the Canvas)
    Pages/Sample/MainContent/CellView.qml        cell table
    Pages/Sample/Sidebar/Basic/Groups/Structure.qml   file filter, crystal label
    Pages/Sample/Sidebar/Basic/Groups/Atoms.qml       fractional columns
    Pages/Sample/Sidebar/Basic/Groups/UnitCell.qml    parameters
    Pages/Sample/Sidebar/Basic/Groups/Display.qml     view settings
    Pages/Sample/Sidebar/Extra/Groups/Symmetry.qml    space group shown; KPointGrid.qml moves out
    Pages/Sample/Sidebar/Extra/Layout.qml             K-point group removed
    Pages/Method/Sidebar/.../Groups/KPoints.qml       new: k-point grid (from Sample/Extra)
    Pages/Method/...                                  Run button gating
    logic/method.py, method.py                        KPoints
examples/CIF/NaCl.cif, Si.cif, graphite.cif, ZrO2.cif
                                                      (cubic F, cubic diamond, hexagonal γ = 120°,
                                                      monoclinic β ≈ 99° baddeleyite: three cell shapes,
                                                      two of them non-orthogonal)
examples/XYZ/nacl_extended.xyz                        the same NaCl as extended XYZ with Lattice=
tests/test_logic_cell.py, test_logic_scene.py, test_logic_sample.py (CIF), test_py_parts.py
```

## 7. Steps

1. **Model and readers** (logic + proxy + tests, no GUI change visible except the Source
   line and the checkbox): `Cell`, `read_cif`, `Lattice=`, `load`, `build_scene`, the proxy
   properties, the `(atom, image)` selection. Independent of the renderer. The Canvas keeps
   working on the scene with a small change in three places: draw `sampleSceneAtoms` and
   `sampleSceneBonds`, ring from each scene atom's `selected` flag instead of
   `selected.includes(index)`, and pick with `sampleSelectSceneAtom(index, …)`, since the
   array index is a scene index once images exist.
2. **Sample and Method tabs**: Unit cell, Display, Cell tab, Atoms columns; k-point group
   moved to the Method sidebar; Run button gating.
3. **QtQuick3D viewer**: replace the Canvas; cell edges, boundary atoms, repeat, axes gizmo,
   pick. Check against the current Canvas on the XYZ examples (same selection behaviour),
   then on the CIF examples.
4. Optional, only if step 3 is postponed: draw `sampleCellEdges` in the Canvas (one loop
   after the bonds) so crystals are visible meanwhile.

## 8. Tests

* `Cell`: `from_parameters` (cubic, hexagonal, triclinic against known volumes) matches
  gemmi's `orth.mat`; parameters derived back from vectors; a rotated extended-XYZ lattice
  keeps its vectors; fractional ↔ Cartesian round trip; reciprocal without 2π.
* `read_cif`: NaCl (8 atoms, all wrapped into [0, 1), `Fm-3m`, labels Na1…Cl8), a P1 file,
  a symop-only file (space group filled in), `Na+`/`Cl-` type symbols, a file without a
  cell, without atoms, with partial occupancy, an unknown element; gemmi missing (patched
  import) gives the load error.
* `read_xyz`: without `Lattice=`; with `Lattice=` and no `pbc`; with `pbc="F F F"`
  (molecule); with `pbc="T T F"` (refused).
* `formula`: NaCl cell → `ClNa`, Z = 4; benzene unchanged `C6H6`.
* `build_scene`: molecule equals atoms and bonds as before. NaCl with boundary atoms: 27
  scene atoms (Na 8 + 3 × 2 = 14, Cl 1 + 3 × 4 = 13), no two scene atoms closer than
  0.1 Å. NaCl repeat 2 × 1 × 1 without boundary atoms: 16 atoms; with boundary atoms: no
  coincident atoms and no zero-length bond. Bond count across the cell boundary, 12 edges
  of the block, centre and extent.
* Proxy: the scene is built once per change (counted); ticking *Fix* and selecting both
  emit `sceneChanged`; `setViewRepeat` above the limit is refused; `fx` present for a
  molecule; selecting Na1 and its [1 0 0] image measures 5.6400 Å; a table click selects
  image (0, 0, 0); `loadStructure` on CIF resets the selection and the electronic state;
  `coordinates` default per system; `canRun` false for a crystal with ORCA (through the
  `PyBackend` relay); `OrcaAdapter.input_text` raises for a periodic sample.
* GUI: the viewer cannot be screenshot on the offscreen platform (QtQuick3D needs an RHI
  backend; a `QQuickView` grab came back blank), so the viewer smoke test runs with a real
  window as the existing smoke scripts do, and the pytest suite covers the scene, not the
  pixels.

## 9. Decisions taken in this proposal

1. **QtQuick3D, adapted from EasyDiffractionBeta's `StructureViewTab.qml`** (section 2).
   Not VTK/PyVista: a `QWidget` viewer cannot sit inside the QML window and MoleditPy's
   code is LGPL/GPL. Not a web viewer: two languages and two owners of the selection. The
   scene model keeps the choice reversible.
2. **Full P1 cell content in `atoms`**, symmetry expanded by gemmi at load; the space group
   symbol is informational. No asymmetric unit, no symmetry library. *Confirmed.*
3. **Periodicity comes from the file.** The checkbox stays read-only; "add a box to a
   molecule" and "strip the cell" are not offered. *Confirmed.*
4. **Display repeat and boundary atoms are view settings in the Sample part**, built into
   the scene in Python so they are tested and shared by any renderer; they never reach an
   engine input. *Confirmed.*
5. **K-point grid belongs to `Method`**: the control moves from the Sample page's Extra
   controls to the Method sidebar, and the value lives in `logic/method.py`. *Confirmed.*
6. **Atoms stay Cartesian internally**; fractional coordinates are derived for display.
7. **CIF through gemmi, no ASE.** gemmi is installed and handles symmetry; POSCAR and
   CASTEP `.cell` are small hand-written readers later, as `read_xyz` was. gemmi is
   imported lazily, so XYZ keeps working without it.
8. **The cell stores its vectors**; a, b, c, α, β, γ are derived (3.1).
9. **Atoms are wrapped into [0, 1) at load**, and boundary atoms are added on the outer
   faces of the drawn block (3.1, 3.3).
10. **Partially occupied sites are refused**, not resolved (3.2).
11. **A crystal's formula is reduced**, Hill order, with Z (3.1): `ClNa`, Z = 4.
12. **The selection holds `(atom, image)` pairs** from the start, so measurements in a
    crystal are right across cell boundaries (3.4). `selectAtom` keeps its signature for
    the tables; the viewer uses the new `selectSceneAtom`.

## 10. Gaps to know about

* Measurements use the drawn images, not the nearest image: picking Na1 and a Cl in the
  next cell gives that distance, which is what the user clicked, not necessarily the
  shortest Na–Cl contact.
* No point-group or space-group detection (spglib not installed); the space group comes
  from the file or its symmetry operations.
* Missing hydrogens in a CIF are not detected (5.4).
* Molecular crystals are drawn as the wrapped fragments; completing molecules across the
  cell boundary is not done.
* Overlay labels are not hidden by atoms in front of them (section 4).
* Nothing new is saved with the project: the loaded structure was already not saved
  (FILE_LOAD_DONE.md), and the cell and the view settings (`viewRepeat`,
  `viewBoundaryAtoms`, `coordinates`) join that list.
* Bond search is O(N²) over the drawn scene: about 0.25 s for 1000 scene atoms, about 1 s at
  the 2000-atom limit, on each change of the view settings.
* `Instancing` is not used, so scenes are capped at 2000 atoms (3.4).
* The bond rule (1.2 × the sum of covalent radii) was made for molecules. In metal oxides
  it also joins close metal atoms: ZrO₂ shows Zr–Zr bonds of 3.4 Å.

## 11. Implementation notes

Where the code differs from the text above, and why.

* **Selection in the viewer.** `sceneAtoms` carries no `selected` flag. A separate
  `selectedSceneAtoms` (indices into `sceneAtoms`, on `selectionChanged`) rings the picked
  copies, so a click does not send the whole atom list to QML again. `sceneChanged`
  follows `atomsChanged` (the *Fix* flag) only.
* **No site count.** `site_count` / `siteCount` and the `site` field on `Atom` were left out:
  nothing reads them yet.
* **`Cell`** has `lengths` and `angles` (three values each) instead of six properties, and
  a cell given by `Lattice=` must span a volume (`'The lattice vectors span no volume.'`).
* **Readers.** `Sample.load` picks `read_cif` for `.cif` and `read_xyz` for anything else, so
  *All files* still loads XYZ. A file that is not CIF is reported as `'The file is not a
  CIF file: …'`. An unknown element is named by its site: `'Site Q1: "Qq" is not an
  element.'`. Without an H–M symbol or symmetry operations the space group is `''`.
* **Atoms table.** Fractional columns are headed `x`, `y`, `z` (the crystallographic
  usage), not `a`, `b`, `c`, which read as cell lengths.
* **Viewer.**
  * A crystal opens tilted (12°, −34°, −8°, the EasyDiffractionBeta default) so that the
    cell reads as a box; a molecule opens as in its file.
  * Labels switch off whenever the scene has more than 100 atoms, not only on loading.
  * The view-along buttons show letters on empty tool buttons, because Font Awesome 5 has
    no letter glyphs.
  * Fixed atoms get an orange shell, selected ones a larger accent shell.
  * Viewer-only display choices (cell, axes) are in a `Globals.ViewSettings` singleton.
* **Not done.** The Calculations notes of 5.8 (*Vibrational frequencies*: molecules only;
  *Positions and cell* enabled for a crystal). Crystals now run on Quantum ESPRESSO
  (section 12). The symmetry tolerance control of 5.7 is not shown.
* **Examples.** `examples/CIF/` holds NaCl, Si (origin choice 2), graphite and monoclinic
  ZrO₂; `examples/XYZ/NaCl_extended.xyz` is the same NaCl as extended XYZ.
* **QML gotchas met on the way.**
  * Qt Quick items inside a `View3D` become part of its 3D scene, so the axis letters sit
    beside the gizmo's `View3D`.
  * `mapFrom3DScene` gives stale positions until the bindings of a change have settled,
    so the labels are re-placed through `Qt.callLater`.
  * EasyApp's `SpinBox` buttons call `increase()`, which emits no `valueModified`, so
    `valueChanged` is used and backend-driven changes are skipped.
  * `Grid` skips items of zero width, so an empty corner cell is a space.
* **Verification.**
  * 143 pytest tests pass.
  * Smoke-tested in the app with scripted clicks, no QML warnings:
    * benzene: picking, Ctrl add, background clear, rotation;
    * NaCl: 27 scene atoms; Na1 and its copy along a give `distance = 5.6402 Å`;
      2 × 2 × 2 repeat; *Fix* and the selection drawn;
    * a 40-atom cell: 4 × 4 × 3 accepted (1920 atoms), 4 × 4 × 4 refused, with the spin box
      snapping back;
    * ZrO₂ along b; graphite 3 × 3 × 1 along c; the Cell tab; the Symmetry group;
    * the Method page: the reason shown, Run disabled, grid 5 × 5 × 2 for graphite;
    * back to a molecule.

## 12. Quantum ESPRESSO runner (added after the periodic viewer)

Crystals run on Quantum ESPRESSO's pw.x, the second engine adapter
(`logic/engines/quantum_espresso.py`, output reader `quantum_espresso_output.py`).

* **Engine choice follows the sample.** The Method part holds one adapter per engine and
  makes the first one that can run the sample active: ORCA for a molecule, Quantum ESPRESSO
  for a crystal. Both cards are shown; the other one is faded with its reason, as
  GENERAL_DESIGN.md 3.4 describes. *Re-detect* probes every engine; *Configure paths…* sets
  the active one's executable. Each engine keeps its own `Method` (from
  `EngineAdapter.default_method()`), so going back to a molecule restores the ORCA settings.
  The choice lists follow the active engine, and rows without choices (auxiliary basis,
  solvation, integration grid) and the stability check are hidden for Quantum ESPRESSO.
* **One pw.x run per workflow, then phonons.** A single point is `scf`; an optimisation is
  `relax`, or `vc-relax` for *Positions and cell*. The first SCF of a relaxation is the
  energy at the input geometry, so a single point there needs no second run. *Vibrational
  frequencies* are the phonons at Γ: ph.x on what pw.x left in `tmp/`, then dynmat.x with
  `asr = 'crystal'`, so the three acoustic modes are zero and are left out. Raman is refused.
  Phonons of an insulator need *Fixed* occupations: with smearing its density of states at
  the Fermi level is about zero and ph.x diverges (seen on Si: |ddv_scf|² → 10¹³⁵). With
  fixed occupations ph.x also computes the Born charges (`epsil`), so dynmat.x gives IR
  intensities; with smearing (metals) the modes come without them.
* **Several programs per job.** An adapter returns its input files (`input_files`) and the
  programs to run on them (`commands`); `JobRunner` starts each when the one before ended
  with exit code 0, all writing to the one output file. ph.x and dynmat.x are found beside
  pw.x by swapping its `pw` prefix: `pw.exe` → `ph.exe`, `pw.x` → `ph.x`, so Windows and
  Linux names both work.
* **Input.** `ibrav = 0` with the cell and Cartesian positions in Å; the Method k-point grid
  as `K_POINTS automatic`; *Occupations* on the Method page (System group): cold smearing
  (0.01 Ry, the default, right for any ground state) or fixed, with 4 empty bands counted
  from the UPF valence charges so the gap shows; `nspin = 2` with `tot_magnetization` from the multiplicity for *Spin-polarised*;
  D3 / D3(BJ) through `vdw_corr`. Fixed atoms get `0 0 0` flags and switch symmetry off
  (`nosym`), because pw.x stops when the fixed atoms break a symmetry it found at the start.
* **Pseudopotentials.** One folder, found as pw.x finds it (`ESPRESSO_PSEUDO`,
  `~/espresso/pseudo`) or as `pseudo` beside the `bin` folder of pw.x. Exactly one UPF file
  per element, named after it; two files for an element is an error naming both. Cutoffs
  come from `cutoffs.json` (`{"Si": {"cutoff_wfc": 30, "cutoff_rho": 240}}`), the largest
  over the sample's elements. Checked with SSSP v2 PBE Efficiency
  (`mix-sssp-pbe-eff-lib-v2`), whose `cutoffs.json` is in this format; an SSSP 1.x JSON
  (with `filename`, `md5`, … per element) is read the same way.
* **Functionals.** The folder's own UPF files are one library, each subfolder holding UPF
  files another (`pseudo/pbesol/` with its own `cutoffs.json`). Each library is named after
  the functional its UPF headers state (v2 `functional="…"`, v1 *Exchange-Correlation
  functional* line; `PBESOL` and `SLA PW PSX PSC` both read as PBEsol), and the Method
  page offers those functionals: choosing one chooses its library's `pseudo_dir`. No
  `input_dft` is written; pw.x takes the functional from the pseudopotentials, so they
  always agree, and a file in the library made with another functional is an error. Where
  two libraries share a functional the first wins (the folder's own files, then subfolders
  by name). Checked with SSSP 1.3.0 PBEsol Efficiency in `F:\QE\pseudo\pbesol`: pw.x
  reports `Exchange-correlation= PBESOL`. Hybrids (through `input_dft` on the PBE library)
  and vdW-DF are not offered yet.
* **Results.** Energies in Eh (Ry / 2). Band edges from the eigenvalues of the last SCF,
  filling N/2 bands (N per spin channel) at every k-point: the Summary shows *Band gap*,
  or *Fermi energy* for a metal. The gap is taken on the SCF k-points only, so a band edge
  between them is missed: graphite on 5 × 5 × 2 shows 2.5 eV instead of 0. The
  optimisation card reads the input positions (in alat units) and the last
  `ATOMIC_POSITIONS (angstrom)` block.
* **Summary page.** The frequencies card shows the IR view and column only when the modes
  have IR intensities, and Raman likewise; otherwise it shows the nearest view that has
  numbers (`shownView`, derived from the chosen `frequencyView`). The modes table re-measures
  its columns when one appears, because EasyApp sizes them once, when the header is made.
* **Gaps.** OpenMP threads are not limited, so pw.x uses every core although the Run card
  says serial. Bonds in the optimisation card ignore periodic images.
* **Verification of the phonons.** In the app: primitive Si, fixed occupations, 16 s,
  optical mode 523 cm⁻¹ (measured 520), IR 0; primitive NaCl, 43 s, TO mode 168.6 cm⁻¹
  (measured about 164), IR 87 km/mol, gap 5.10 eV. The NaCl output is test data.
* **Verification.** pw.x 7.5 (Windows build) with SSSP-style PBE pseudopotentials: Si scf
  (gap 0.69 eV), NaCl scf (5.10 eV), Si relax with and without a fixed atom, Si vc-relax,
  spin-polarised Si, graphite. Three outputs are test data; 157 pytest tests pass. In the
  app: Si single point run from the Method page, Summary tiles, and back to benzene on ORCA.
