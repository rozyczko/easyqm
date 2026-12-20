# EasyQuantum — proof of concept 1 (PoC1)

*A walk-through shell: benzene in, ORCA selected, three calculations configured, run locally.*

Status: implemented in the working tree (XYZ reader, temporary 2D viewer), not committed.
Builds on the Project page and `Backends/Py` layout (see `src/EasyQM/Backends/Py/README.md`).
Section 10 lists where the implementation departs from the text.

The shell was later extended to run the current job with ORCA, locally and serially, with
the output followed live; that design is section 6.4.1. Earlier sections that call running
out of scope describe the shell as first built and point there. Loading XYZ files and
selecting atoms in the viewer and the Atoms table came after that (6.2.1).

---

## 1. Goal and scope

PoC1 makes the five-step workflow clickable end to end with real state behind every control
that the user is meant to touch, while keeping every engine-facing piece a stub. A reviewer
should be able to start the app, open the Sample tab and see benzene, tick calculations and
see the workflow strip update, choose a functional and basis set on the Method tab, and watch
the status bar follow along. No input file is written, no process is started.

In scope:

| Tab | PoC1 content |
|---|---|
| Project | as already implemented (state, create / open, details, auto-save) |
| Sample | premade benzene; **Viewer** main tab live; Atoms, Bonds, Cell main tabs disabled; sidebar: *Structure* (load from XYZ file, 6.2.1; source line live, periodic unchecked), *Atoms* (table bound to the model, rows select atoms, Fix column live, Add / Remove disabled), *Electronic state* (static), *Unit cell* and *Display* (empty, collapsed) |
| Calculations | table with three rows (Single point energy, Geometry optimisation, Vibrational frequencies) with live checkboxes; *Resulting workflow* strip; sidebar groups for the three with the Basic controls of the mockup; *Excited states* and *Electronic properties* as collapsed placeholders |
| Method | one engine card (ORCA) with detection result; Run card that runs the workflow locally and serially and shows the live output (6.4.1); sidebar *Level of theory*, *System*, *SCF* with all Basic controls of the mockup bound to state |
| Summary | *Results* tab with stat tiles, the geometry optimisation card and the vibrational frequencies card, each shown only when the last job's output contains it (6.7); other tabs and the sidebar untouched |
| Status bar | Project, Sample (formula and atom count), Calculations (count), Engine (name and version if found), Job, Saved |

Out of scope (PoC2 and later): parallel and remote runs, input preview, structure formats
other than XYZ (ASE), editing coordinates, bonds and cell tables, measurement labels drawn
in the viewer, PSI4 / CASTEP, cost estimate, step unlocking, persistence of sample / calculation /
method settings and of results in `project.json`, mode animation, and the Summary sidebar,
Report and Output tabs.

## 2. Design rules carried over

1. Two layers per page, as in the Project page: Qt-free logic in
   `Backends/Py/logic/`, a `QObject` proxy in `Backends/Py/`, GUI access only through
   `Gui/Globals/BackendWrapper.qml` with flat names (`sampleFormula`,
   `calculationsSetSelected(...)`).
2. The logic layer is plain dataclasses and enums with no knowledge of Qt or of the GUI
   layout. Every list the GUI shows (functionals, basis sets, calculation rows) is produced
   by the logic layer so that later engines only add data.
3. Engine knowledge lives in an adapter. PoC1 has one adapter, `OrcaAdapter`. In the
   shell it only knew how to detect itself and which choices it offers; with 6.4.1 it also
   writes the input, builds the command line and judges the output. Starting the process is
   the runner's job, not the adapter's.
4. Cross-part relays are wired in `PyBackend`, never between proxies directly, and never in
   QML.
5. No mock backend, no dummy data in QML. Placeholders are empty groups or disabled
   controls.

## 3. Logic layer (`Backends/Py/logic/`)

### 3.1 `sample.py`

```python
@dataclass
class Atom:
    label: str        # 'C1'
    element: str      # 'C'
    x: float; y: float; z: float   # Å, Cartesian
    fixed: bool = False            # optimiser constraint (used by Calculations)

class Sample:
    name: str = ''                 # 'benzene'
    source: str = ''               # 'benzene.xyz'
    atoms: list[Atom]
    periodic: bool = False
    charge: int = 0
    multiplicity: int = 1

    formula -> str                 # Hill order: 'C6H6'
    atom_count -> int
    bonds -> list[tuple[int, int]] # pairs closer than 1.2 * (r_i + r_j), covalent radii table for H, C, N, O, F, S, Cl, P, Si
    summary -> str                 # 'benzene.xyz · C6H6 · 12 atoms'
    load_xyz(path) -> None         # read_xyz, then charge 0 and the lowest multiplicity
    @classmethod benzene() -> Sample   # loads Resources/structures/benzene.xyz

read_xyz(text) -> list[Atom]       # module function, see 6.2.1
find_bonds(atoms) -> list[tuple[int, int]]
```

`benzene.xyz` is a new file under `src/EasyQM/Resources/structures/` with the mockup's
D6h geometry (C–C 1.3915 Å, C–H 1.08 Å, molecule in the xy plane, labels C1…C6, H7…H12).
A small XYZ reader is used instead of ASE because ASE is not installed in the `era`
environment. Other formats can come through ASE later without changing `Sample`.
`logic/elements.py` holds the element symbols and the covalent radii (Cordero et al. 2008,
H to Cm) used by the reader and by `find_bonds`.

Point group detection is not done; the "D6h (detected)" badge from the mockup is omitted.

### 3.2 `calculations.py`

```python
class CalculationType(Enum):
    SINGLE_POINT = 'single_point'
    GEOMETRY_OPTIMISATION = 'geometry_optimisation'
    VIBRATIONAL_FREQUENCIES = 'vibrational_frequencies'

@dataclass(frozen=True)
class CalculationInfo:      # one table row; the catalogue is a tuple of these
    type: CalculationType
    name: str               # 'Single point energy'
    description: str
    results: str            # 'E_total, orbital energies, HOMO–LUMO gap, dipole'
    notes: str              # '' or 'Runs after optimisation'

CATALOGUE: tuple[CalculationInfo, ...]   # the three PoC1 rows, in table order

@dataclass
class SinglePointOptions:
    print_orbitals: bool = True
    geometry: str = 'optimised'          # 'optimised' | 'input'

@dataclass
class GeometryOptimisationOptions:
    convergence: str = 'tight'           # 'loose' | 'normal' | 'tight' | 'verytight'
    max_steps: int = 100
    optimise: str = 'positions'          # 'positions' | 'positions_and_cell'
    keep_trajectory: bool = True

@dataclass
class VibrationalFrequenciesOptions:
    type: str = 'analytical'             # 'analytical' | 'numerical'
    temperature: float = 298.15          # K
    pressure: float = 1.0                # atm
    raman: bool = False

class Calculations:
    selected: list[CalculationType]      # insertion order is irrelevant; workflow() orders
    single_point: SinglePointOptions
    geometry_optimisation: GeometryOptimisationOptions
    vibrational_frequencies: VibrationalFrequenciesOptions

    set_selected(type, bool)
    is_selected(type) -> bool
    workflow() -> list[CalculationType]  # fixed dependency order: optimisation, single point, frequencies
    selected_names() -> list[str]        # for Project.calculations
```

Option choice lists are module-level tuples of `(value, label)` next to the dataclass they
belong to, so the proxy can hand them to combo boxes. The "Constraints" row of the mockup
is derived, not stored: it shows the number of atoms with `fixed` set, taken from the
sample.

The workflow strip order is a fixed rule in PoC1 (optimisation first, then single point at
the optimised geometry, then frequencies). Dragging to reorder is not offered.

### 3.3 `method.py`

```python
@dataclass
class Method:
    family: str = 'DFT'                  # 'HF' | 'DFT'
    functional: str = 'B3LYP'
    dispersion: str = 'D3(BJ)'
    basis_set: str = 'def2-TZVP'
    auxiliary_basis: str = 'def2/J (RIJCOSX)'
    reference: str = 'RKS'               # 'RKS' | 'UKS' | 'ROKS'
    solvation: str = 'None'
    scf_convergence: str = 'Tight'
    scf_max_iterations: int = 125
    integration_grid: str = 'DefGrid2'
    stability_check: bool = False

@dataclass
class RunSettings:
    cores: int = 1          # serial runs only (6.4.1); was 8 in the shell
    memory_gb: int = 16
```

`Method` holds values only. The permitted values come from the engine adapter so that the
same `Method` can later be checked against PSI4 or CASTEP capabilities.

### 3.4 `engines/base.py` and `engines/orca.py`

```python
@dataclass(frozen=True)
class EngineInfo:
    found: bool
    version: str = ''      # '6.0.1' or ''
    path: str = ''         # executable path or ''
    detail: str = ''       # 'MPI (OpenMPI 4.1)' etc., '' in PoC1

@dataclass(frozen=True)
class Capabilities:        # every choice list the Method sidebar needs
    families: tuple[str, ...]
    functionals: tuple[str, ...]
    dispersions: tuple[str, ...]
    basis_sets: tuple[str, ...]
    auxiliary_bases: tuple[str, ...]
    references: tuple[str, ...]
    solvations: tuple[str, ...]
    scf_convergences: tuple[str, ...]
    integration_grids: tuple[str, ...]

class EngineAdapter(ABC):
    name: str                                    # 'ORCA'
    input_file_name = 'job.inp'
    output_file_name = 'job.out'                 # the engine's standard output
    executable: str | None                       # user-configured path, tried before PATH
    def detect(self) -> EngineInfo
    def capabilities(self) -> Capabilities
    def input_text(self, sample, calculations, method, settings) -> str      # 6.4.1
    def command(self, executable, input_path) -> list[str]                  # [executable, 'job.inp']
    def succeeded(self, output: str) -> bool                                # 6.4.1
```

The shell had `write_input()` and `run()` stubs raising `NotImplementedError`. Running
replaced them with the three methods above: the adapter produces text and judges text, and
`logic/runner.py` (6.4.1) is the only code that starts a process.

`OrcaAdapter.detect()` tries the configured path, then `shutil.which('orca')`. When found,
the version is read from the executable's parent folder name if it looks like a version
(`/opt/orca/6.0.1/orca`). Otherwise ORCA is started once with a missing input file in a
temporary folder: it prints its banner (`Program Version 6.1.1`) and stops within about a
second. `capabilities()` returns a hard-coded, ORCA-shaped set:

| List | Values |
|---|---|
| families | HF, DFT |
| functionals | B3LYP, PBE, PBE0, TPSS, ωB97X-D3, M06-2X |
| dispersions | None, D3(BJ), D3, D4 |
| basis_sets | def2-SVP, def2-TZVP, def2-TZVPP, def2-QZVP, cc-pVDZ, cc-pVTZ |
| auxiliary_bases | def2/J (RIJCOSX), def2/JK, None |
| references | RKS (closed shell), UKS (unrestricted), ROKS |
| solvations | None, CPCM (water), SMD (water) |
| scf_convergences | Loose (1e-5 Eh), Normal (1e-6 Eh), Tight (1e-8 Eh), VeryTight (1e-9 Eh) |
| integration_grids | DefGrid1, DefGrid2, DefGrid3 |

Keys are the short tokens (`Tight`, `RKS`); the labels in parentheses are display text
returned alongside, in the same `(value, label)` form as the calculation options.

`Engine` enum in `logic/project.py` stays as it is; the adapter's `name` maps to
`Engine.ORCA`.

### 3.5 `project.py`

Unchanged. `sample_name` receives the sample's formula plus atom count
(`'C6H6, 12 atoms'`), `calculations` the selected names, `engine` the adapter name. These
are relayed by `PyBackend` (section 5). `file_format` stays at 1.

## 4. Proxy layer (`Backends/Py/`)

One proxy per page, following `project.py`: signals per property group, `Property` getters,
`Slot` setters that return early when the value is unchanged, no logic.

### 4.1 `sample.py` — `Sample(QObject)`

| Property | Type | Notes |
|---|---|---|
| `name`, `source`, `formula`, `summary` | str | read-only |
| `atomCount` | int | read-only |
| `periodic` | bool | read-only in PoC1 (always false) |
| `charge`, `multiplicity` | int | read-only in PoC1 |
| `atoms` | QVariantList | `[{label, element, x, y, z, fixed}]`; one signal `atomsChanged` |
| `bonds` | QVariantList | `[[i, j], …]` for the viewer |
| `fixedCount` | int | for the Constraints row on the Calculations sidebar |

| `selectedAtoms` | QVariantList | atom indices in the order picked; `selectionChanged` (6.2.1) |
| `selectionText` | str | `C1, C2`, or `7 atoms` for more than four |

Slots: `setAtomFixed(index, bool)` (on a selected atom: every selected atom), `loadXyz(path)`,
`selectAtom(index, mode)` with mode `only`, `toggle` or `range`, `clearSelection()`. Signals: `loadError(message)`, and `externalSampleChanged` for `PyBackend`.

Coordinates are rounded to four decimals in the proxy, not in the logic.

### 4.2 `calculations.py` — `Calculations(QObject)`

| Property | Type | Notes |
|---|---|---|
| `rows` | QVariantList | `[{type, name, description, results, notes, selected}]` from the catalogue |
| `selectedCount` | int | |
| `workflow` | QVariantList | `[{step, label}]` for the strip, e.g. `{1, 'Geometry optimisation'}`, `{2, 'Single point energy (at optimised geometry)'}` |
| `singlePointPrintOrbitals`, `singlePointGeometry`, `singlePointGeometryChoices` | | |
| `optConvergence`, `optConvergenceChoices`, `optMaxSteps`, `optOptimise`, `optOptimiseChoices`, `optKeepTrajectory` | | |
| `freqType`, `freqTypeChoices`, `freqTemperature`, `freqPressure`, `freqRaman` | | |

Slots: `setSelected(type: str, bool)` and one setter per option. Choice lists are
constant properties of `[{value, label}]`. Signals: `selectionChanged`,
`singlePointChanged`, `optimisationChanged`, `frequenciesChanged`,
`externalCalculationsChanged`.

### 4.3 `method.py` — `Method(QObject)`

| Property | Type | Notes |
|---|---|---|
| `engineName` | str | `'ORCA'` |
| `engineFound`, `engineVersion`, `enginePath`, `engineDetail` | | from the last `detect()` |
| `engineCardText` | str | `'Version 6.0.1'` or `'Not detected'` for the card subtitle |
| `family`, `functional`, `dispersion`, `basisSet`, `auxiliaryBasis`, `reference`, `solvation`, `scfConvergence`, `scfMaxIterations`, `integrationGrid`, `stabilityCheck` | | each with a `…Choices` constant list where the mockup shows a combo box |
| `cores`, `memoryGb` | int | run settings |

Slots: `redetect()`, `setEnginePath(path)` (6.4.1), one setter per value. Signals:
`engineChanged`, `levelOfTheoryChanged`, `systemChanged`, `scfChanged`, `runSettingsChanged`.

Detection runs once in the proxy constructor and on `redetect()`. It is synchronous; the
version probe of 3.4 adds about a second when the folder name carries no version.

### 4.4 `py_backend.py`

```python
class PyBackend(QObject):
    def __init__(self, parent=None):
        self._project = Project(parent=self)
        self._sample = Sample(parent=self)               # loads benzene in its constructor
        self._calculations = Calculations(parent=self)
        self._method = Method(parent=self)               # OrcaAdapter
        self._connect_parts()
```

Properties `project`, `sample`, `calculations`, `method`, all `constant=True`.

## 5. Connections between parts

| Source signal | Target | Effect |
|---|---|---|
| `sample.externalSampleChanged` | `project.setSampleName(f'{formula}, {n} atoms')` | status bar and Project card |
| `calculations.selectionChanged` | `project.setCalculations(selected_names)` | Project card |
| `method.engineChanged` | `project.setEngine(engine_name)` | Project card, status bar |
| `project.externalProjectChanged` | nothing in PoC1 | sample, calculations and method keep their in-memory state because they are not persisted yet |
| `method.engineChanged` | `job.set_executable(path or '')` | the runner uses the detected executable (6.4.1) |
| `project.createdChanged`, `project.locationChanged` | `job.set_root_folder(location or '')` | runs go into the project folder once it exists (6.4.1) |
| `job.stateChanged` | `project.setStatus(state)` | Project card, status bar Job item, `project.json` (6.4.1) |
| `job.stateChanged` | `results.clear(label)` when running; `results.set_results(adapter.parse(output))` when ended | Summary Results tab (6.7) |

The three relays are also fired once at the end of `PyBackend.__init__` so a freshly
started app already shows the sample and engine on the Project card. Because every
`project.set…` goes through `_apply`, these relays never flag a project as unsaved before
it is created, and after creation they are saved like any other edit.

Calculations needs `fixedCount` from the sample for its Constraints row. That is read in
QML from `sampleFixedCount`; no Python relay is needed.

## 6. GUI (`Gui/`)

### 6.1 `Globals/BackendWrapper.qml`

New sections, flat names, same conventions as the project section:

```qml
// Sample page
readonly property string sampleFormula: activeBackend.sample.formula
readonly property var    sampleAtoms:   activeBackend.sample.atoms
readonly property var    sampleBonds:   activeBackend.sample.bonds
function sampleSetAtomFixed(index, value) { activeBackend.sample.setAtomFixed(index, value) }
// … summary, atomCount, periodic, charge, multiplicity, fixedCount

// Calculations page
readonly property var calculationsRows:      activeBackend.calculations.rows
readonly property var calculationsWorkflow:  activeBackend.calculations.workflow
function calculationsSetSelected(type, value) { … }
// … option properties, choices and setters

// Method page
readonly property bool   methodEngineFound: activeBackend.method.engineFound
function methodRedetect() { … }
// … level of theory, system, SCF, run settings
```

### 6.2 Sample page

`Layout.qml`: keep the four main tabs; set `enabled: false` on Atoms, Bonds and Cell tab
buttons. Sidebar unchanged in structure.

**`MainContent/StructureView.qml`** — the viewer. **Temporary 2D implementation**, marked
as such in a comment at the top of the file; the QtQuick3D viewer replaces it later behind
the same `sampleAtoms` / `sampleBonds` properties.

* A `Canvas` that draws the molecule in orthographic projection: a rotation (two angles,
  changed by dragging) and a zoom (wheel) applied to the coordinates, atoms sorted by depth
  and painted back to front as discs with a darker outline, bonds as lines between atom
  centres. Depth only affects paint order, nothing else.
* Colour and radius per element come from a small lookup in `Gui/Components/AtomStyle.js`
  (C grey, H white, N blue, O red, default pink), shared with the future 3D viewer.
* Labels are painted at the disc centre when the *labels* toolbar button is checked.
* Toolbar (top-right row of `EaElements.ToolButton`): ball-and-stick / wireframe / spacefill
  as a mutually exclusive group that only changes disc and bond scale; labels toggle;
  "fit to view" resets rotation and zoom. The measure button is present but disabled; select
  and clear selection work (6.2.1).
* Bottom line: the hint `Rotate: drag · Zoom: wheel` on the right, and the "Selected" readout
  on the left with the distance, angle or dihedral of the selected atoms (6.2.1). Pan, the
  measurement label on the bond and the axes gizmo are omitted.

**`Sidebar/Basic/Groups/Structure.qml`**: `EaElements.SideBarButton` "Load structure from
file…" (6.2.1); row "Source:" with a read-only `TextField` bound to
`sampleSummary`; `EaElements.CheckBox` "Periodic" bound read-only to `samplePeriodic`, `enabled: false`, with the
hint "molecule" next to it.

**`Groups/Atoms.qml`**: `EaComponents.TableView` with the ERA header / delegate pattern:

| Column | Delegate | Bound to |
|---|---|---|
| No. | `TableViewLabel` | `index + 1` |
| Label | `TableViewLabel` | `sampleAtoms[index].label` |
| El. | `TableViewLabel` | `.element` |
| x, y, z (Å) | `TableViewLabel`, right-aligned, 4 decimals | `.x` `.y` `.z` |
| Fix | `TableViewCheckBox` | `.fixed`, `onToggled: sampleSetAtomFixed(index, checked)` |

Below: "Add atom" and "Remove" `SideBarButton`s with `enabled: false`, and a right-aligned
minor label `N atoms · Cartesian · Å`.

**`Groups/ElectronicState.qml`**: Charge `TextField` and Multiplicity `ComboBox` showing
`sampleCharge` / `sampleMultiplicity`, `enabled: false`.

**`Groups/UnitCell.qml`, `Groups/Display.qml`**: left empty, `collapsed: true`. The
trailing badges of the mockup ("disabled", "selected", "off", "D6h (detected)") are omitted
in PoC1: `EaElements.GroupBox` has no slot for text at the right of the title, and adding
one to the framework is outside this PoC.

#### 6.2.1 Loading a structure and selecting atoms

**Loading.** *Load structure from file…* opens a `FileDialog` (`XYZ files (*.xyz)`, `All
files`) and calls `sampleLoadXyz(selectedFile)`. It is disabled while a job runs, since that
job was set up for the current structure.

`logic/sample.py` `read_xyz(text)` reads the first frame of an XYZ file: the atom count, a
comment line, then `element x y z` per atom in Å. The element column may be a symbol in any
case (`cl`, `CL`), an atomic number, or a label starting with the symbol (`C12`, `Cl_a`);
two-letter symbols are tried before one-letter ones. Columns after z (extended XYZ) and
further frames (trajectories) are ignored. Labels are numbered in file order, as for
benzene. A bad count, missing lines, an unknown element or a non-number raises
`ValueError` naming the atom; `Sample.load_xyz` then leaves the sample unchanged.

XYZ carries no charge or spin, so a load sets the charge to 0 and the multiplicity to the
lowest the electron count allows: 1 for an even count, 2 for an odd one. The SCF reference
is not switched, so a radical needs UKS or ROKS chosen on the Method page. Fix flags start
cleared, as the atoms are new.

The proxy's `loadXyz(path)` takes the dialog's `file://` URL or a plain path. On success it
clears the selection and emits `sampleChanged`, `atomsChanged`, `selectionChanged` and
`externalSampleChanged` (Project card and status bar); the viewer resets its rotation and
zoom. On failure it emits `loadError(message)`, which the Structure group shows in
`Gui/Components/MessageDialog.qml`, the error dialog taken out of the Project page so both
pages share it.

The original file is not copied into the project folder and the loaded structure is not
restored after a restart; both belong to persisting the sample (decision 4).

**Selection.** The selection is a list of atom indices in the Sample part, not in the
viewer, so the viewer, the Atoms table, and later the Atoms main tab, measurement and
"fix selected" all read the same one. It is view state: not saved, cleared by a load.

| Where | Action | Effect |
|---|---|---|
| Atoms table row | click | select only this atom |
| | Ctrl-click | add the atom, or take it out if selected |
| | Shift-click | select the rows from the last plain or Ctrl-clicked row to this one, replacing the selection |
| | tick *Fix* on a selected row | fix or free every selected atom; on an unselected row, that atom only; the selection is unchanged |
| Viewer, select mode on | click on an atom | as a row click; the nearest atom wins where discs overlap |
| | Ctrl- or Shift-click on an atom | as a row Ctrl-click (atoms in space have no order, so no range) |
| | click on the background | clear the selection |
| | drag | rotate, never selects (a click moves less than 4 px) |
| Toolbar | *Select atoms* | toggle select mode (on by default); off, clicks only rotate |
| | *Clear selection* | clear; enabled when something is selected |

Selected atoms have an accent-coloured ring in the viewer and the highlighted row colour in
the table. Picking an atom in the viewer scrolls its row into view. The viewer's bottom-left
readout shows `Selected: C1, C2` from `selectionText`.

**Measurement.** With two, three or four atoms selected, the readout adds what they define,
taken in the order the atoms were picked: `Selected: C1, C2 – distance = 1.3915 Å`, the
angle at the middle atom `– angle = 120.00°`, or the dihedral about the middle two
`– dihedral = −59.85°`, from −180° to 180° and positive clockwise looking from the second
atom to the third (IUPAC). Other counts show the labels only. A measurement that is not
defined, an angle with an atom on the vertex or a dihedral with three atoms on a line, reads
`angle undefined` or `dihedral undefined`. A Shift range is in index order, so a range of
four consecutive atoms gives the dihedral along that chain.

The values come from `logic/geometry.py`, `distance`, `angle`, `dihedral` and `measure`,
which `find_bonds` and the Summary geometry table use too. The Sample part formats them as
`selectionMeasurement` (4 decimals in Å, 2 in degrees, typographic minus). The *Measure*
toolbar button stays disabled: it is meant for labels drawn on the structure, as in the
mock-up, which are not done.

### 6.3 Calculations page

**`MainContent/CalculationsView.qml`**: a `Column` with two `EaElements.GroupBox`-like cards
(plain `Rectangle` with the mockup's headers; no sidebar group box in the main area):

* *Calculations to perform* — `EaComponents.TableView` over `calculationsRows` with
  columns checkbox (`TableViewCheckBox`, `onToggled: calculationsSetSelected(type, checked)`),
  Calculation (bold), Description, Main results, Requires / notes. Header right side shows
  `N selected`; the cost estimate text is omitted.
* *Resulting workflow* — a `Row` of `Components.StatusPill`-style chips: first the
  structure chip `Structure (C6H6)` from `sampleFormula`, then one chip per entry of
  `calculationsWorkflow` with an arrow glyph between. Below, a minor label
  "Order is resolved automatically from dependencies."

**`Sidebar/Basic/Layout.qml`**: five groups in the mockup's order (optimisation,
frequencies, single point, excited states, electronic properties). The optimisation group
starts open, the others collapsed; the framework's auto-collapse keeps one group open at a
time, so the groups are not bound to the ticked rows. The last two have an empty group file. The NMR, transition-state, band
structure and phonon groups and their files are removed from PoC1.

| Group | Controls (all bound) |
|---|---|
| Geometry optimisation | Convergence `ComboBox`, Max. steps `TextField` (int validator), Optimise `ComboBox`, Constraints read-only `TextField` `None (N frozen)` from `sampleFixedCount`, Keep trajectory `CheckBox` |
| Vibrational frequencies | Type `ComboBox`, Temperature `TextField` with unit `K`, Pressure `TextField` with unit `atm`, Raman intensities `CheckBox` |
| Single point energy | Print orbitals `CheckBox`, Geometry `ComboBox` |

Label / control rows reuse the two-column `Row` pattern from
`Project/Sidebar/Basic/Groups/ProjectDetails.qml`. That pattern is lifted into
`Gui/Components/LabelledField.qml` (label width, field width, optional unit suffix) and the
combo box over a backend choice list into `Gui/Components/ChoiceComboBox.qml`, so the
Calculations and Method sidebars do not copy them.

### 6.4 Method page

**`MainContent/MethodView.qml`**:

* *Engine* card header with "Re-detect" (`onClicked: methodRedetect()`) and "Configure
  paths…" (`enabled: false`). One `Gui/Components/EngineCard.qml`: name, status pill
  (`Found` green / `Not found` orange, reusing `StatusPill` with an extra `found` mapping),
  subtitle from `methodEngineCardText`, path in monospace. PSI4 and CASTEP cards are not
  shown.
* *Run* card: "Run locally" / "Remote / cluster (later)" as a two-button group with the
  second disabled; Cores and Memory `TextField`s bound to `methodCores` / `methodMemoryGb`;
  "Preview input", "Save inputs", "Run workflow", "Stop" buttons. Step strip: one chip
  per `calculationsWorkflow` entry. Progress bar hidden. Log area below. In the shell all
  four buttons were disabled, the chips grey and the log area a placeholder; 6.4.1 makes
  Run, Stop, the chips and the log live.

**`Sidebar/Basic/Groups/LevelOfTheory.qml`**: Method, Functional, Dispersion, Basis set,
Auxiliary basis — five `LabelledField` rows with `ComboBox`es filled from the `…Choices`
lists; Functional and Dispersion rows are `enabled: methodFamily === 'DFT'`.

**`Groups/System.qml`**: Charge and Multiplicity read-only from `sampleCharge` /
`sampleMultiplicity` (disabled, as in the mockup), Reference and Solvation combos.

**`Groups/Scf.qml`**: Convergence combo, Max. iterations text field, Integration grid
combo, Stability check checkbox.

**`Sidebar/Extra/Groups/EngineSpecific.qml`**: unchanged placeholder, title
"Engine-specific (ORCA)".

#### 6.4.1 Running the current job

*Run workflow* runs the ticked calculations with the installed ORCA, on this machine, on
one core. While it runs, the log area shows ORCA's output as it is written. The same view
shows the complete output once the job has ended.

**Finding ORCA.** An install outside `PATH`, such as `F:\ORCA\orca.exe`, is set with
*Configure paths…*: a file dialog picks the executable, `Method.setEnginePath()` hands it
to the adapter and re-detects. The path is a machine setting, not a project one, so it is
kept in `QSettings` (organisation *EasyScience*, application *EasyQM*, key
`engines/ORCA/executable`) and read back when the app starts. An empty path goes back to
`PATH`. Detection and the version probe are described in 3.4.

**One input file, one process, one output file.** `OrcaAdapter.input_text()` writes the
whole workflow as one ORCA input:

| Ticked | ORCA input |
|---|---|
| Single point | the method line only; *Print orbitals* adds `PrintMOs` |
| Geometry optimisation | `LooseOpt` / `Opt` / `TightOpt` / `VeryTightOpt`; `%geom MaxIter n`; one `{C i C}` Cartesian constraint per atom ticked *Fix* (0-based) |
| Vibrational frequencies | `Freq`, or `NumFreq` when *Numerical* or *Raman* is chosen; `%freq Temp T Pressure p`; *Raman* adds `%elprop Polar 1` |
| Single point *at optimised geometry*, with optimisation | nothing extra: the optimisation's final energy is that single point |
| Single point *at input geometry*, with optimisation | a first job with the single point, then `$new_job` and the optimisation (and frequencies) job |

ORCA runs frequencies at the optimised geometry when `Opt` and `Freq` share a job, which is
why one job is enough in every other case. Raman switches to numerical frequencies because
ORCA's analytical route lacks the polarisability derivatives for most functionals (B3LYP
stops with an input error). The workflow strip follows the same rule: with *Use input
geometry* the single point is step 1, "(at input geometry)".

Method values become keywords on the `!` line:

| Value | Keyword |
|---|---|
| DFT | functional, dispersion (omitted for *None*), reference `RKS` / `UKS` / `ROKS` |
| HF | `HF` and `RHF` / `UHF` / `ROHF` for the reference; functional and dispersion are ignored |
| Basis, grid | as chosen (`def2-TZVP`, `DefGrid2`) |
| Auxiliary basis | `def2/J RIJCOSX`, `def2/JK RIJK`, or `NoRI` |
| Solvation | `CPCM(water)`, `SMD(water)`, or nothing |
| SCF convergence | `LooseSCF` / `NormalSCF` / `TightSCF` / `VeryTightSCF`; `%scf MaxIter n`, plus `STABPerform true` for *Stability check* |
| Memory | `%maxcore` = 75 % of *Memory* in MB, since ORCA may exceed it |

There is no `%pal` block, so ORCA runs serially. The Cores field shows 1 and is disabled.
Charge and multiplicity come from the sample. Every keyword was checked against ORCA 6.1.1.
Impossible combinations, such as ROKS for a closed-shell singlet, are left to ORCA: its
error message appears in the output and the job ends as *Failed*.

**Run folder.** Every run gets a new numbered folder, so earlier output is never
overwritten:

```
<project folder>/runs/001/      once a project has been created
%TEMP%/EasyQM/runs/001/         before that (the Project page already says so)
    job.inp   job.out   job.gbw   job.xyz   job_trj.xyz   job.hess   ...
```

**Process.** `logic/runner.py` is Qt-free, as `JobRunner` in GENERAL_DESIGN.md section 4
asks:

* `new_run_folder(root)` creates the next numbered folder.
* `JobRunner.start(command, folder, output)` starts `orca.exe job.inp` with
  `subprocess.Popen`, with the run folder as working directory and standard output and
  error redirected straight into `job.out`. On Windows `CREATE_NO_WINDOW` keeps console
  windows from appearing.
* `poll()` returns the exit code once the process has ended. `read_new()` returns the text
  appended to `job.out` since the last call, decoded incrementally so a UTF-8 character
  split across two reads is not lost. `finish()` reads the rest and closes the files.
* `stop()` ends ORCA together with the `orca_scf`, `orca_scfgrad` and other processes it
  started: `taskkill /T /F` on Windows, the process group on Linux and macOS.

**Following the output.** The output is shown live, not only at the end, because it costs
the same: ORCA writes to a file anyway, and reading what was appended every half second
serves both a running and a finished job. Nothing depends on ORCA flushing a pipe. The Qt
side is a new backend part, `Backends/Py/job.py`:

| Property / slot / signal | Meaning |
|---|---|
| `state`, `stateLabel`, `running` | `idle` → `running` → `completed` / `failed` / `stopped` |
| `message` | "Running ORCA, serial", "Completed in 1 min 00 s", "ORCA ended with exit code 25 after 4 s; see the output", "Stopped after 6 s", or why the job could not start |
| `folder`, `inputPath`, `outputPath` | the current run's files |
| `output`, `outputChanged` | the whole output text; cleared when a job starts, complete when it ends |
| `outputAppended(text)` | what ORCA wrote since the last poll, every 500 ms while it runs |
| `run()`, `stop()` | start the current workflow; stop it |

A job has *completed* when ORCA exits with code 0 and its output contains
`ORCA TERMINATED NORMALLY` (`OrcaAdapter.succeeded()`). Any other exit is *failed*; Stop
gives *stopped*. Quitting the app stops a running job, so no ORCA process is left behind.
Job takes the logic objects of the sample, calculations and method, read when a job starts,
and the adapter. Its executable and root folder are set by the relays in section 5, and
its state is relayed to the project status. `ProjectStatus` gains `stopped`, and the
status pill shows it in orange.

**GUI.**

* *Run workflow* is enabled when the engine is found, at least one calculation is ticked,
  and no job is running. *Stop* is enabled while a job runs. Memory is locked while it runs.
* The step chips take the job state: grey before the first run, then blue, green, red or
  orange. All steps run in one ORCA process, so per-step progress is not shown.
* A status line under the strip shows the state pill, the message and the output path, with
  *Open output* (system editor) and *Open folder* (file browser).
* `Gui/Components/LogView.qml` is the log area, a read-only monospace `TextArea` in a
  `Flickable` that fills the rest of the page. Its `text` is bound to `jobOutput`, and it
  appends `jobOutputAppended` chunks. It follows the end unless the user has scrolled up.
  When the complete output arrives at the end of a job, it is not reloaded if the view
  already holds it. The Summary page can reuse the component for the output viewer.
* *Preview input* and *Save inputs* stay disabled: ORCA echoes the input file at the top
  of its output, and `job.inp` is in the run folder.

**Left for later.** Parallel runs (`%pal` and the Cores field), progress per step, input
preview, reattaching to a job after a restart, and the
*Keep trajectory* and *Positions and cell* options. ORCA always writes `job_trj.xyz`, and
molecules have no cell, so neither option changes the input.

### 6.5 Status bar

Add `Calculations` (`calculationsSelectedCount` + " selected", blank when zero) between
Sample and Engine. Sample shows `projectSampleName`. Engine shows `methodEngineName` plus
the version when found. Job and Saved unchanged.

### 6.6 App bar

Unchanged. The Reset button keeps resetting the project only; sample, calculations and
method are not reset in PoC1 because they are not persisted.

### 6.7 Summary page: Results tab

The *Results* tab shows the results of the last job, as in `QML_MOCKUPS/05_summary.png`:
a row of stat tiles, then the *Geometry optimisation* card on the left and the *Vibrational
frequencies* card on the right. **A tile or card is shown only when its numbers are in the
output.** Visibility follows the data, not the ticks on the Calculations page, so a
result is never shown empty, and changing ticks after a run cannot hide what was computed.
A card that is alone takes the full width.

**What shows when**, by workflow:

| Job | Tiles | Cards |
|---|---|---|
| Single point | Final energy, HOMO–LUMO gap, Dipole moment | none |
| + Geometry optimisation | adds Optimisation | Geometry optimisation, full width |
| + Frequencies | adds Imaginary modes, Gibbs free energy | Vibrational frequencies (both cards side by side after an optimisation) |
| + Raman | — | adds the *Raman spectrum* toggle |
| Failed or stopped | whatever the output got to | likewise |

How this was checked against real ORCA runs is in section 10 (last bullet).

**Parsing.** `OrcaAdapter.parse(output)` hands the output text to
`logic/engines/orca_output.py`, which fills the engine-agnostic `logic/results.py`
`Results` (GENERAL_DESIGN.md section 4, rule 2). Each value comes from the last block of
its kind, which after an optimisation is the one at the final geometry; a missing block
leaves the value None, so a failed or stopped job shows what it got to.

| `Results` field | ORCA output | Shown as |
|---|---|---|
| `final_energy` | last `FINAL SINGLE POINT ENERGY` | tile *Final energy (Eh)*, detail: method, e.g. `B3LYP-D3(BJ)/def2-SVP` |
| `optimisation.converged`, `cycles`, `energies` | `GEOMETRY OPTIMIZATION CYCLE n`, `THE OPTIMIZATION HAS CONVERGED`, energies from the first cycle on | tile *Optimisation*: Converged (green) / Not converged (red), `n steps · ΔE = … kcal/mol` |
| `optimisation.initial`, `final` | first coordinate block of the optimisation, last coordinate block | geometry table |
| `optimisation.criteria` | last `Geometry convergence` table | convergence table |
| `homo`, `lumo` | last `ORBITAL ENERGIES` table, eV (spin-up table for UKS) | tile *HOMO–LUMO gap (eV)* |
| `dipole` | last `Magnitude (Debye)` | tile *Dipole moment (D)*, "at the final / input geometry" |
| `frequencies.modes` | `VIBRATIONAL FREQUENCIES` from the first vibration on, `IR SPECTRUM` intensities, `RAMAN SPECTRUM` activities | tile *Imaginary modes* (orange when not 0, detail with ZPE), spectrum, table |
| `frequencies.gibbs_free_energy`, `temperature`, `pressure`, `zero_point_energy` | thermochemistry block | tile *Gibbs free energy (Eh)*, `298.15 K, 1 atm` |

**Geometry optimisation card.** The table pairs bond *i* with angle *i*, as the mock-up
does: bonds are found in the initial geometry (covalent radii, the same rule as the viewer,
`sample.find_bonds`), angles are every pair of bonds sharing an atom, and both are measured
in the initial and the final geometry. Three rows are shown, with "… n more rows · show all"
to expand. Below, the convergence table lists ORCA's criteria of the last cycle with value,
tolerance and a check or cross icon. ORCA may signal convergence with some criteria unmet
("step convergence is overachieved"), so the table can show crosses under a green
*Converged*; both are what ORCA reported. *Open final structure in viewer* is left out until
the Sample page can show a second geometry.

**Vibrational frequencies card.** Toggle buttons choose *IR spectrum*, *Raman spectrum*
(only when Raman activities exist) or *Table (n modes)*.

* `Gui/Components/StickSpectrum.qml` is a Canvas chart: one stick per real mode at its
  wavenumber, height in percent of the strongest; imaginary modes are left out of the chart
  and listed in the table. One hue, checked for 3:1 contrast and lightness against the
  light and dark page backgrounds; recessive grid; no legend for the single series.
  Hovering a stick (hit area wider than the 2 px stick) shows a tooltip with wavenumber,
  mode number and intensity; clicking selects the mode.
* The table lists every vibration: mode number, wavenumber (imaginary ones in orange and
  marked), IR intensity, and Raman activity when present. Clicking a row selects the mode.
* The spectrum and the table share the selected mode, which *Animate selected mode* will
  play; the button is present and disabled. Symmetry labels and mode descriptions of the
  mock-up ("C-H wag · A2u") need point-group detection and are left out.

**Backend.** `Backends/Py/results.py` is the Summary part. It formats everything for
display, so the QML has no number formatting: `available`, `placeholder` ("No results yet…",
"The results appear here when the job has ended.", "The output of the last job holds no
results."), `tiles` (`[{title, value, detail, tone}]`, only the tiles whose values exist),
`hasOptimisation`, `geometryRows`, `convergenceRows`, `hasFrequencies`, `hasRaman`, `modes`.
`PyBackend` clears it when a job starts, remembering the method label, and fills it from
`adapter.parse(job.output)` when the job ends. The results live in memory; after a restart
the tab is empty until the next run.

**Components.** `Gui/Components/StatTile.qml` and `StickSpectrum.qml` are the
`StatTile` and `StickSpectrum` of GENERAL_DESIGN.md section 4.

**Left out of PoC1**, compared with the mock-up:

* Symmetry labels and mode descriptions ("C-H wag · A2u"): need point-group detection.
* *Open final structure in viewer*: the Sample page shows one geometry only.
* *Animate selected mode*: the button is present and disabled; design in 6.7.1.
* Persistence: results live in memory, so after a restart the tab is empty until the next
  run.
* Convergence crosses under a green *Converged* are not a bug: ORCA can signal convergence
  with criteria unmet, and the table shows what ORCA reported.

#### 6.7.1 Animate selected mode (design, not implemented)

The button sits on the Summary page, in the frequencies card, as in the mock-up. Clicking a
stick or a table row already selects the mode it will play.

1. **Data.** `orca_output.py` reads the `NORMAL MODES` table (blocks of six columns, one row
   per Cartesian component, 3N rows) into a displacement vector per atom for each mode, and
   the geometry the frequencies were computed at (the last coordinate block). `Mode` gains
   `displacements: list[tuple[float, float, float]]`; `Frequencies` gains `geometry`. About
   40 lines plus a test on `tests/data/orca_water_opt_freq.out`, which then needs its
   `NORMAL MODES` block filled in.
2. **Motion.** Each atom is drawn at `position + A·sin(φ)·d`, where `d` is its displacement
   and `A` is scaled so the largest displacement of the mode is about 0.3 Å. A looping
   `NumberAnimation` drives `φ` from 0 to 2π, about one cycle per second. Bonds keep the
   equilibrium connectivity, so they stretch and bend instead of appearing and vanishing.
3. **Where it plays.** A small viewer inside the frequencies card, not the Sample page:
   switching tabs would hide the spectrum, and the Sample page shows the input geometry,
   not the optimised one. In the card the user clicks through sticks and watches each mode
   without leaving the page.
4. **Reuse.** The drawing moves out of the temporary 2D `StructureView.qml` into a
   `Gui/Components/MoleculeView.qml` that takes `atoms` and `bonds`. The Sample page and the
   frequencies card both use it, and the QtQuick3D viewer replaces it later behind the same
   inputs. The animation is GUI-only: the proxy hands over the geometry and the selected
   mode's displacements once, and QML computes the frames; a dozen atoms per frame is
   cheap.
5. **Extras, if wanted.** An amplitude slider, and a static view with displacement arrows,
   which also suits the printed report.

## 7. Files

```
src/EasyQM/
  Resources/structures/benzene.xyz                       new
  Backends/Py/
    logic/sample.py  calculations.py  method.py          new
    logic/engines/__init__.py  base.py  orca.py          new
    sample.py  calculations.py  method.py                new (proxies)
    helpers.py                                           new (apply, choices)
    py_backend.py                                        add parts and relays
    README.md                                            mention engines/ and the relay table
  Gui/
    Globals/BackendWrapper.qml                           add sample / calculations / method sections
    Components/LabelledField.qml  ChoiceComboBox.qml  EngineCard.qml  AtomStyle.js   new; qmldir updated
    StatusBar.qml                                        Calculations item, engine version
    Pages/Sample/Layout.qml                              disable three main tabs
    Pages/Sample/MainContent/StructureView.qml           viewer
    Pages/Sample/Sidebar/Basic/Groups/{Structure,Atoms,ElectronicState}.qml
    Pages/Calculations/MainContent/CalculationsView.qml
    Pages/Calculations/Sidebar/Basic/Layout.qml          five groups
    Pages/Calculations/Sidebar/Basic/Groups/{SinglePointEnergy,GeometryOptimisation,VibrationalFrequencies}.qml
    Pages/Calculations/Sidebar/Basic/Groups/{NmrShielding,TransitionStateSearch,BandStructure,Phonons}.qml   removed
    Pages/Method/MainContent/MethodView.qml
    Pages/Method/Sidebar/Basic/Groups/{LevelOfTheory,System,Scf}.qml
tests/
  test_logic_sample.py  test_logic_calculations.py  test_logic_orca.py   new (Method defaults are checked in test_logic_orca.py)
  test_py_parts.py                                                     new (Sample, Calculations, Method proxies and the PyBackend relays)
```

Running the job (6.4.1) added or changed:

```
src/EasyQM/
  Backends/Py/
    logic/runner.py                    new: JobState, new_run_folder, JobRunner
    logic/engines/base.py  orca.py     input_text, command, succeeded; configured path; banner version
    logic/calculations.py              workflow puts a single point at the input geometry first
    logic/method.py                    RunSettings.cores = 1
    logic/project.py                   ProjectStatus.STOPPED
    job.py                             new: Job part
    method.py                          setEnginePath, QSettings; adapter / info / logic / run_settings for PyBackend
    sample.py  calculations.py         `logic` accessor; Calculations.workflowChanged
    helpers.py                         to_local_path (moved from project.py)
    py_backend.py                      job part and its three relays
  Gui/
    Globals/BackendWrapper.qml         job section, methodSetEnginePath, jobOutputAppended
    Components/LogView.qml             new; qmldir updated
    Components/StatusPill.qml          'stopped' in orange
    Pages/Method/MainContent/MethodView.qml   Configure paths, Run, Stop, chips, status line, log
tests/
  test_logic_runner.py                 new
  test_logic_orca.py  test_logic_calculations.py  test_py_parts.py   input generation, version probe, Job part, relays
```

The Summary Results tab (6.7) added or changed:

```
src/EasyQM/
  Backends/Py/
    logic/results.py                   new: Results schema, bonds_and_angles
    logic/engines/orca_output.py       new: ORCA output parser
    logic/engines/base.py  orca.py     parse()
    logic/sample.py                    find_bonds() shared with the results
    logic/method.py                    describe(): 'B3LYP-D3(BJ)/def2-TZVP'
    results.py                         new: Results part
    py_backend.py                      results part and its relay
  Gui/
    Globals/BackendWrapper.qml         results section
    Components/StatTile.qml  StickSpectrum.qml   new; qmldir updated
    Pages/Summary/MainContent/ResultsView.qml
tests/
  data/orca_water_opt_freq.out         ORCA 6.1 output blocks for water
  test_logic_results.py                new
  test_py_parts.py                     Results part and relay
```

Loading and selection (6.2.1) added or changed:

```
src/EasyQM/
  Backends/Py/
    logic/elements.py                  new: symbols, covalent radii, atomic_number
    logic/sample.py                    read_xyz, load_xyz resets the electronic state
    logic/geometry.py                  new: distance, angle, dihedral, measure
    logic/results.py                   uses geometry.py
    sample.py                          loadXyz, loadError, selection, selectionMeasurement
  Gui/
    Globals/BackendWrapper.qml         sampleLoadXyz, sampleLoadError, selection, measurement
    Components/MessageDialog.qml       new, from the Project page; qmldir updated
    Components/AtomStyle.js            Jmol colours for the other elements up to Rn
    Pages/Project/Sidebar/Basic/Groups/GetStarted.qml   uses MessageDialog
    Pages/Sample/MainContent/StructureView.qml          selection ring, picking, select / clear buttons, readout
    Pages/Sample/Sidebar/Basic/Groups/Structure.qml     load button, file dialog, error dialog
    Pages/Sample/Sidebar/Basic/Groups/Atoms.qml         row selection
    Pages/Summary/MainContent/ResultsView.qml           pressDelay 0 (section 10)
tests/
  test_logic_sample.py  test_py_parts.py   reader variants and errors, selection, load relay
  test_logic_geometry.py                   new: distance, angle, dihedral sign and range
```

## 8. Tests

Logic (no Qt):

* `benzene()` loads 12 atoms, formula `C6H6`, 12 bonds (6 C–C, 6 C–H), summary string.
* XYZ reader (6.2.1): symbol, atomic-number and label element columns; extended XYZ
  columns and further frames ignored; a bad count, missing lines, an unknown element, a
  bad coordinate and a binary file rejected with `ValueError` and the sample unchanged; a
  load resets charge, multiplicity (methyl radical → doublet) and fix flags; CH3Br bonds
  use the bromine radius; the element table is complete.
* `Calculations.workflow()` orders optimisation → single point → frequencies regardless of
  tick order; empty when nothing is ticked; `selected_names()` matches.
* `Method` defaults are all members of `OrcaAdapter.capabilities()`.
* `OrcaAdapter.detect()` with `shutil.which` monkeypatched to `None` and to
  `/opt/orca/6.0.1/orca` gives `found=False` and `found=True, version='6.0.1'`.
* Running (6.4.1): the ORCA input for each row of the table in 6.4.1, the HF and other
  method keywords, `ValueError` with nothing ticked, the success line, and the banner
  version probe with `subprocess.run` monkeypatched. The runner is tested with Python as
  the engine: numbered folders, output written to the file and read incrementally, exit
  code, and `stop()`.
* Results (6.7): `tests/data/orca_water_opt_freq.out` holds ORCA 6.1 output blocks for
  water (two optimisation cycles, one imaginary mode, IR and Raman tables, thermochemistry).
  Its parse is checked field by field; a single-point slice gives no optimisation and no
  frequencies; an empty or failed output gives empty results; water's bonds and angle are
  measured in both geometries.

Proxies (with the existing `qcore_application` fixture):

* Setters emit once and only on change; `setAtomFixed` updates `atoms` and `fixedCount`.
* Geometry: distance, angle, dihedral at 0, 180, +90 and −90 degrees, undefined cases,
  `measure` by atom count. `selectionMeasurement` for 1 to 5 picked benzene atoms, a
  negative dihedral and an undefined one.
* Selection: select, add, take out, replace, clear; Shift ranges in both directions from
  the anchor, which Ctrl-click moves and clearing forgets; `selectionText` for few and many
  atoms; one signal per change. `setAtomFixed` on a selected row fixes every selected atom,
  on an unselected row only that one. `loadXyz` with a `file://` URL replaces the structure,
  clears the selection and emits the four signals; a missing or bad file emits `loadError`
  and keeps structure and selection; `PyBackend` relays a load to `project.sampleName`.
* `PyBackend()` constructs, and after construction `project.sampleName == 'C6H6, 12 atoms'`,
  `project.engine == 'ORCA'`, and ticking a calculation updates `project.calculations`.
* A created project with auto-save on is written to disk when a calculation is ticked.
* `Method.setEnginePath` with a temporary settings file: the path reaches the adapter and a
  new `Method` reads it back.
* `Job` with a script adapter that runs the input as Python: completed with streamed output,
  failed on an exit code or a missing success line, no start without an engine or a ticked
  calculation, stopped. `PyBackend` relays the job state to the project status and the
  project folder to the job.
* `Results` offers only the tiles and cards whose data exist, formats them as shown, and
  gives the right placeholder before, during and after a job. `PyBackend` clears it when a
  job starts and fills it from the output when the job ends.

GUI smoke check, manual: the Probe.qml approach from the Project page work, reading
`Globals.BackendWrapper.sampleAtoms.length`, toggling a calculation and reading
`calculationsWorkflow`, and asserting zero QML warnings at start-up.

## 9. Decisions taken in this proposal

These are the choices a reviewer is most likely to want to change:

1. **XYZ reader instead of ASE.** ASE is not in the environment, and XYZ is what the
   engines write. Loading reads XYZ only (6.2.1); other formats come with ASE.
2. **2D canvas viewer for now.** The QtQuick3D viewer is deferred; the canvas file is
   marked temporary and consumes the same backend properties the 3D one will.
   *Superseded:* the QtQuick3D viewer of PERIODIC-DESIGN.md replaced the canvas.
3. **Fix column is the only editable cell** of the Atoms table. It is the one value the
   Calculations sidebar consumes; coordinates stay read-only until PoC2.
4. **Calculation and method settings are not persisted** in `project.json`, and neither is
   a loaded structure: the premade benzene is loaded at start, and `file_format` stays
   1. Persisting them is a PoC2 item together with structure files in the project folder.
5. **Detection is a configured path, then `shutil.which`.** The shell used `PATH` only and
   did not run the engine. Running added the configured path and the one-second banner
   probe for the version (3.4).
6. **Three catalogue rows, not nine.** The disabled rows for other calculations are part of
   the multi-engine story and are added with the second engine.
7. **Fixed workflow order.** Optimisation, single point, frequencies, except that a single
   point at the input geometry goes first. The order follows from the geometry each step
   needs, so drag-to-reorder is not offered.
8. **Runs are local, serial, and one ORCA process per workflow** (6.4.1). The output is
   followed live from the output file; parsing it is left to the Summary page.

## 10. Implementation notes

Where the code departs from the sections above, and why:

* **Choice tokens.** Option and method values are short tokens (`tight`, `D3BJ`, `RKS`)
  with separate display labels, and `Method` defaults use the tokens, so a test can assert
  every default is one of the adapter's choices.
* **Sidebar groups are not bound to the ticked rows.** EasyApp collapses the other groups
  when one is opened, which would fight a `collapsed` binding.
* **Table width in the main area.** EasyApp's `TableView` sizes its flexible column once,
  when the header is created, which is before the main area has its final width. The
  Calculations table re-runs that sizing from `onWidthChanged`.
* **Empty values on the Project card** show a dash: an empty EasyApp `Label` is hidden and
  the card's `Grid` would skip its cell.
* **Combo boxes are fed label strings.** The EasyApplication `ComboBox` delegate reads
  `model[textRole]` unless `Array.isArray(control.model)`, and a list never passes that
  check after going through the `model` property, so `{value, label}` objects gave empty
  popup items. `ChoiceComboBox` passes the labels as the model and maps the index back to
  the value.
* **Rows of EasyApp tables are clicked through a TapHandler, with `pressDelay: 0`.** The
  delegate's own MouseArea rejects presses, and `EaComponents.TableView` sets
  `pressDelay: 10`; the press it replays after the delay never reaches a pointer handler,
  so row clicks were lost. The Atoms table and the Summary tables set the delay to 0. The
  Summary modes table had the same fault since 6.7; it was found here, by clicking rows in
  the scripted GUI check instead of setting the selection directly.
* **Verification.** 107 pytest tests pass (`C:/Anaconda3/envs/era/python.exe -m pytest tests`),
  ruff check and format pass with the ERA settings, and a scripted run of the real app
  through every page reports zero QML warnings; screenshots of the Sample, Calculations and
  Method pages were compared against the mock-ups.
* **Running, checked with ORCA 6.1.1 at `F:\ORCA`.** Each keyword mapping was run on H2
  first. In the app, an HF/def2-SVP optimisation plus single point of benzene completed in
  about a minute, with the output scrolling while ORCA wrote it and no QML warnings. Stop
  ended ORCA and its child processes within a second. The full default workflow (B3LYP
  D3(BJ), tight optimisation, single point and analytical frequencies) with def2-SVP
  completed in 4 min 07 s. The optimisation converged with no imaginary modes, and the
  output reached the view in 74 pieces.
* **Summary Results tab, checked in the app** with the outputs of real ORCA 6.1.1 runs:
  a single point shows three tiles and no cards; an optimisation adds its tile and a
  full-width geometry card; the full workflow shows all six tiles and both cards (30 modes,
  strongest IR band at 692 cm⁻¹); an H2 job with Raman adds the Raman spectrum toggle. A job
  run from the Method page fills the tab when it ends. No QML warnings.
* **Loading and selection, checked in the app** with scripted mouse clicks: a viewer click
  selects an atom, Ctrl-click adds one, a background click clears; a table row click
  selects, Ctrl-click adds, Shift-click selects a range; ticking *Fix* on a selected row
  fixes every selected atom without changing the selection; picking atom 10
  scrolls the table to it. Loading a bromobenzene XYZ through `sampleLoadXyz` with a
  `file://` URL redraws the viewer (Br in its own colour), updates the source line, the
  Project card and the status bar; a missing file shows the error dialog and keeps the
  structure. Clicking a row of the Summary modes table now selects the mode. No QML
  warnings.
* **Measurement, checked in the app** on `examples/XYZ/ethanol.xyz`: C1, C2 gives
  `distance = 1.5120 Å`, C1, C2, O3 `angle = 107.80°`, H6, C1, C2, O3 `dihedral = −59.85°`
  and H7, C1, C2, O3 `59.85°` (staggered), C1, C2, O3, H4 `180.00°` (anti).
