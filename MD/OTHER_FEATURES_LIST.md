# EasyQM — features worth borrowing from other quantum chemistry GUIs

*A comparison with Materials Studio, HyperChem, Qurcuma, Avogadro, QuantumATK and AMS, and a
list of what to add next. Based on the code as of 20 December 2026 (branch `castep` at
`418e273`). Revised the same day after two reviews (`OTHER_FEATURES_REVIEW_GPT.md`,
`OTHER_FEATURES_REVIEW_DS.md`); §8 says what changed and what was not accepted.*

This list takes the view of a **general** user of a quantum chemistry GUI: a student, a bench
chemist or a materials scientist. `MD/PLANNED_FEATURES.md` takes the view of a scattering
facility. Where the two overlap, this document gives the rating and refers to that one for
the detail.

---

## 1. Summary

The six packages differ widely, but most of them let the user **build** a structure without
a file, **see** orbitals, densities and vibrations, and **manage** more than one calculation.
EasyQM has good engine coverage (ORCA, Quantum ESPRESSO, CASTEP), but it is weak in those
three places.

A more basic gap comes first. **A project cannot be reopened as it was left.**
`project.json` stores the name, the calculation names, the engine and a status. It does not
store the atoms, the cell, the charge, the method or the options, and parsed results are
never saved. Every feature that compares, repeats or imports a calculation stands on this.

The ten features that matter most to a user, by value:

| # | Feature | Attr. | Difficulty | Comment |
|---|---|---|---|---|
| 1 | Recoverable projects and a record of each run | 5 | M | The base for history, comparison, import and export of "the run's" data |
| 2 | Input preview and "Save inputs", read-only | 5 | S | The buttons exist and are disabled; the adapters already return the files |
| 3 | Output view, and export of curves, structures and images | 5 | S each, M for all | Summary → Output, Export and Units are empty |
| 4 | Parallel local runs | 5 | S CASTEP, S–M ORCA, M QE | CASTEP already passes the core count to OpenMP; only the field is disabled |
| 5 | Vibrational mode animation | 5 | S–M CASTEP and ORCA, M QE | The button exists and is disabled |
| 6 | Force-field "Clean up geometry" and a fast xTB engine | 5 | S–M, and S–M | Makes hand-built structures usable and gives answers quickly |
| 7 | More file formats; import by SMILES, name or database identifier | 4 | S formats, M the rest | Removes the need to find an XYZ or CIF file first |
| 8 | Orbital and density isosurfaces | 5 | L | The feature users most associate with a quantum chemistry GUI |
| 9 | Draw-style molecule builder with fragments | 5 | L | The entry point of Avogadro, HyperChem and AMS; small editing features come first |
| 10 | Relaxed scans, transition states and NEB | 4 | M for one ORCA scan, L+ for all | The commonest calculations after optimisation and frequencies |

This table ranks by value to the user. §5 gives the delivery order, which also follows
dependencies and effort, so the two differ: a low-effort item such as atomic charges comes
early there, and undo waits for the edit paths to be unified.

### Scales

* **Attractiveness**, 1–5. 5 = expected by nearly everyone, absence is noticed in the first
  session. 3 = valued by one community (for example surface scientists). 1 = niche, or served
  better by a dedicated program. **These scores are my judgement.** "Another package has it"
  is the only evidence behind them; no user research or usage data supports them.
* **Difficulty** covers engine input, parsing, results schema, GUI and tests. The estimates
  are judgements too, anchored on this code base:
  * **S**, days: enabling Preview input (`input_files()` already returns what `job.py` writes).
  * **M**, a few weeks: saving and restoring the sample, method and options in the project.
  * **L**, a month or more: the CASTEP adapter that this branch added.
  * **XL**: a project of its own.

  Where the three engines differ, the row says so.

## 2. The packages

| Package | Licence | Strength | What to learn from it |
|---|---|---|---|
| **Materials Studio** (BIOVIA) | Commercial | Crystals, surfaces, polymers. Features belong to modules: CASTEP, DMol3, Forcite, Amorphous Cell, Reflex | Builders for surfaces, layers and amorphous cells; quality presets (coarse / medium / fine); the Job Explorer; study tables |
| **HyperChem** (Hypercube), Release 8 | Commercial | Molecules; semi-empirical (AM1, PM3) and force-field methods; teaching | Draw-then-"Model Build" workflow; fast methods for instant feedback; orbital and potential plots straight from a menu |
| **Qurcuma** (C. Hübler) | Open source, GPL-3.0 | Qt 6 / Qt Quick 3D front end to Curcuma; runs ORCA, xtb and Curcuma jobs; interactive MD and optimisation | The closest peer: snapshots as undo, copy and paste of atoms, clash detection with one-click resolve, RMSD overlay, command palette, a script dock, runs over ssh, and an LLM assistant whose tool calls pass an approval policy |
| **Avogadro 2** (2.1) | Open source, BSD | Molecule editor and viewer; input generators for many codes | The drawing tool with automatic hydrogens and live force-field optimisation; the input preview; plugins as Python scripts. Job submission depends on MoleQueue being installed |
| **QuantumATK** (Synopsys) | Commercial | Devices, interfaces, electron transport | Interface and surface builders; the Brillouin-zone and projected-band viewers; convergence studies; a Workflow Builder that exports Python |
| **AMS** (SCM) | Commercial | Molecules and periodic systems in one GUI; ADF, BAND, DFTB, ReaxFF, ML potentials | One window for molecules and crystals; AMSjobs for local and remote queues; AMSspectra, AMSlevels and AMSmovie as focused result viewers; PES scans and NEB as ordinary tasks |

Qurcuma is GPL-3.0 and EasyQM is BSD-3: its ideas can be used, its code cannot.

EasyQM's assistant is not unique: Qurcuma has one too. What EasyQM adds is speech.

## 3. Where EasyQM stands

Checked against the code, and re-checked after the reviews:

| Area | Present | Absent |
|---|---|---|
| Structures | XYZ (also extended, with a cell) and CIF; move and remove atoms; "Add atom" adds a carbon at the origin; fix the selected atoms; Z-matrix table; supercell; point and space group detection | Element choice on adding, element replacement, copy and paste, selection by element, undo; drawing, fragments, bonds with orders, automatic hydrogens; other formats; surfaces; partially periodic structures (refused) |
| Viewer | QtQuick3D with picking, labels, cell, repeats; ball-and-stick, wireframe and space-filling styles; distance, angle and dihedral of the selection in a readout | Isosurfaces, animation, polyhedra, image export. The ruler button is disabled although the measurement works |
| Calculations | Single point, optimisation (also variable cell), frequencies (Γ only for crystals), excited states (ORCA), bands, DOS | Scans, transition states, NEB, conformers, MD, NMR, phonon dispersion |
| Methods | ORCA: HF and DFT, dispersion, CPCM and SMD in water. QE: PBE only (a PBEsol library per functional exists on the unmerged branch `PBEsol`, `c130fea`). CASTEP: PBE, PBEsol and others. k-points, smearing, total spin | Other solvents; MP2 and coupled cluster for the ground state; semi-empirical and force-field methods; hybrids, DFT+U and site moments for crystals |
| Running | One workflow at a time, live log, stop. Each run gets a numbered folder (`runs/001`, `002`, …). Cores field disabled; CASTEP would already use it | A record of each run; reopening an earlier run; queue; remote; restart; import of finished outputs. A job is stopped when the window closes |
| Results | Stat tiles (with optimisation convergence and imaginary-mode count), stick spectra, band and DOS plots, optimisation comparison, live log on the Method page | Saved results (the log is re-parsed each time); Summary → Output, Export, Units and Report are empty; charges; comparison of runs |
| Reading results | `read_results(folder, output)` exists; CASTEP reads `.cell`, `.geom` and `.bands` from the run folder | ORCA and QE read the log only. ORCA and QE call a multi-step job successful if any step's end marker appears; only CASTEP checks every step |
| Extras | LLM assistant with about twenty typed tools, staleness checks and speech | A user-facing scripting interface; engine plugins |

Three smaller facts that later features depend on:

* There are **no atomic masses** in the code (`logic/elements.py` has symbols and radii).
  Thermochemistry, isotopes and mass-weighted mode vectors all need them.
* ORCA's HOMO and LUMO come from the **first spin table** only, so the gap tile is wrong
  for open-shell molecules today.
* The QE DOS input multiplies **every** k-grid dimension by the grid factor, so a vacuum
  axis of 1 would become 2. Harmless until slabs exist.

## 4. Feature list

"Seen in" uses MS (Materials Studio), HC (HyperChem), Qu (Qurcuma), Av (Avogadro),
ATK (QuantumATK) and AMS. "Most" means common across the packages, sometimes through a
module, plugin or the engine behind the GUI. The Qurcuma entries are checked against its
README; the others come from my knowledge of the products and are **not verified per version
or module**. "—" marks groundwork that is not a competitor feature. "Planned" marks a feature
already described in `MD/PLANNED_FEATURES.md`.

### 4.0 Reliability: projects, runs and records

None of this is visible in a feature comparison, and most of §4.4 and §4.5 stands on it.

| Feature | Seen in | Attr. | Diff. | Integration notes |
|---|---|---|---|---|
| Project restores the sample, charge, constraints, method, options and calculations | most | 5 | M | `Project.as_dict` saves summary fields only. Add the per-atom extras of `PLANNED_FEATURES.md` §3.6 (isotope, starting moment, occupancy) to the format now, so it migrates once. Old projects must load and say what they lack |
| A record per run: inputs as written, engine and version, resolved settings, pseudopotential files, status of each step | AMS, MS, Qu | 5 | S–M | `job.record` holds part of this in memory and is lost on exit. One JSON file in the run folder. Keep the geometry before an optimisation is applied to the sample |
| Parsed results saved per run (`results.json`) | — | 5 | S | Results are re-parsed from the log on every state change. Needed to reopen a run without the engine's files |
| Reopen an earlier run of the project | AMS, MS, Qu | 5 | M | After the two rows above. Never show an old run with the current method |
| Completion checked per step | — | 4 | S | For ORCA and QE, a log with one finished step and a truncated later one counts as success. CASTEP's check is the model |
| Results marked as partial or out of date on the Summary page | AMS, MS | 4 | S | The assistant already compares the settings with the last run; show the same to the user |
| "Duplicate this run with changes" | AMS, MS | 3 | S | After reopening |

### 4.1 Building and editing structures

| Feature | Seen in | Attr. | Diff. | Integration notes |
|---|---|---|---|---|
| Element choice when adding an atom; replace the element of the selection; start from an empty sample | most | 5 | S | "Add atom" inserts carbon at the origin and the sidebar keeps at least one atom. The assistant's `add_atom` tool already takes an element and a position |
| Copy, paste and duplicate atoms | Qu, Av, MS | 4 | S | Useful alone, and the draw tool needs it |
| Selection by element or by connected fragment | Av, MS, AMS | 4 | S | Makes the existing "fix the selection" usable for "fix all heavy atoms" |
| Undo and redo for structure edits | most (Qu: snapshots) | 5 | M | Edits reach the structure by several paths: the `Sample` proxy, direct writes of `atom.fixed`, the assistant's tools and the applied optimisation. A snapshot stack must cover all of them and must advance the assistant's revision counters, or its stale-state guard will refuse valid edits. The toolbar's "undo" icon is a reset |
| Clash and close-contact check before a run | Qu, Av | 3 | S | Geometric test on the existing atom list; a warning, not a display style |
| "Save structure as…" (XYZ, CIF) | most | 4 | S | The current geometry; the run's geometry is a separate export (§4.5) |
| "Clean up geometry" with a force field | Av, HC, AMS, MS | 5 | S–M | Either RDKit (UFF, MMFF), which must first perceive bonds from the coordinates and charge and can report unsupported atoms, or GFN-FF through xtb, which needs no bond orders. Keep fixed atoms fixed and the original on failure. Molecules only |
| More file formats: mol, sdf, PDB, POSCAR, CASTEP `.cell`, QE input | most | 4 | S for a few, M for many | Through ASE, as `MD/ASE_USE.md` intends; keep the present XYZ and CIF readers. Say what is lost (bonds, charges, several records) before replacing the sample |
| Import by SMILES, name or PubChem identifier | Av, AMS | 4 | M | RDKit for SMILES to 3D; PubChem's REST service for names. Network access must be optional. Salts, stereochemistry and ambiguous names need handling |
| Fetch crystals from the Crystallography Open Database and the Materials Project | ATK (COD) | 4 | S–M | Planned. COD needs no key; the Materials Project does |
| Constraints by element; frozen distance, angle, dihedral | most | 4 | S–M | Freezing the selection exists. Internal-coordinate constraints map to ORCA `%geom Constraints` and QE's `CONSTRAINTS` card; check what each optimiser accepts |
| Fragment library: functional groups, rings, ligands, solvents | Av, AMS, MS | 4 | M | A folder of XYZ files plus an attach-at-selected-hydrogen operation |
| Draw tool: click to add atoms and bonds, hydrogens added automatically | Av, HC, AMS, MS | 5 | L | Needs bonds with orders, formal charges and attachment points in the sample, drawing in the View3D, and valence rules. The small rows above will show whether the demand is real |
| Add or remove hydrogens; set protonation | Av, HC | 3 | S | Falls out of RDKit once bonds have orders |
| Impose symmetry (symmetrise coordinates, reduce to primitive or conventional cell) | MS, AMS, Av | 3 | S | spglib does this for crystals; molecules can wait |
| Surface (slab) builder: Miller indices, thickness, vacuum, termination | MS, ATK, AMS | 4 | M | ASE `surface` or pymatgen. First define vacuum, wrapping and k-sampling for a slab, and fix the DOS grid factor (§3) |
| Nanostructures: nanotube, ribbon, graphene sheet, nanoparticle | ATK, MS, AMS, Av | 3 | S–M | ASE `build` has them, but tubes and ribbons are partially periodic, which the sample refuses today |
| Point defects: vacancy, substitution, interstitial in a supercell | MS, ATK | 3 | S | Supercell and remove exist; element replacement (first row) completes it |
| Adsorbate placement on a slab | MS, ATK | 3 | M | After the slab builder; ASE `add_adsorbate` covers the simple sites |
| Solvent box or amorphous cell by packing | MS, AMS, ATK | 3 | M | Packmol as an external program. For MD, and for static solvated clusters |
| Interface builder with lattice matching | ATK, MS | 2 | L | Serves adhesion and band alignment as well as transport, but needs large cells |
| Polymer, peptide and nucleic acid builders | MS, HC, Av | 2 | M | The resulting systems are too large for the present engines |
| Disordered alloys (special quasi-random structures) | MS, ATK | 2 | L | Needs an external tool (ATAT, icet) |

### 4.2 Visualisation

| Feature | Seen in | Attr. | Diff. | Integration notes |
|---|---|---|---|---|
| Enable the ruler button | — | 3 | S | The measurement already works; a disabled button says it does not |
| Vibrational mode animation with displacement arrows | most | 5 | S–M CASTEP and ORCA, M QE | Planned. `Mode` needs a vectors field, keyed by the engine's mode number, not the table row. Sources: ORCA `.hess`, CASTEP `.phonon`, and `dynmat.out`, which dynmat.x writes by default with mass-scaled displacements (orthogonal eigenvectors need `fileig`). ORCA and QE need folder-aware readers first. Playback must not change the coordinates or mark the run stale |
| Broadened IR, Raman and UV-Vis spectra with adjustable line shape | most | 4 | S | The DOS already has a broadening control. Keep the sticks; state the width. Raman activity is not a measured intensity |
| Optimisation "movie" with the energy trace | AMS, MS, Av, ATK | 4 | S CASTEP, M ORCA and QE | The CASTEP reader parses every frame and keeps the last; ORCA and QE keep only the first and last geometry |
| Image export: high resolution, transparent background | most | 4 | S | `grabToImage` on the View3D; none exists today |
| Orbital and density isosurfaces | most (not Qu) | 5 | L | Start with a supplied cube file and signed molecular orbitals from `orca_plot`. Then (1) grids per engine: CASTEP `.den_fmt` is a density, QE `pp.x` gives squared wavefunctions, so these are different quantities; (2) marching cubes (scikit-image); (3) a custom `QQuick3DGeometry`. Check origin, axes, units, spin and lobe signs against known data |
| Electrostatic potential mapped on the density surface | HC, AMS, MS, Av | 4 | M | After isosurfaces: a second cube on the same grid and per-vertex colours |
| Orbital energy level diagram | AMS, HC | 4 | S–M | Store all levels with occupations for both spin channels; this also fixes the open-shell gap tile (§3) |
| Projected DOS and "fat" bands | ATK, AMS, MS | 4 | M | Planned. Two features: PDOS on the DOS grid, projections along the k-path. QE `projwfc.x`; CASTEP needs OptaDOS or `.pdos_bin` |
| Coordination polyhedra | MS | 3 | S–M | The other three display styles exist. Needs a coordination search and custom geometry |
| Atoms coloured or labelled by a property (charge, spin, displacement) | most | 3 | S | After charges are parsed (§4.3) |
| Spin density, electron localisation function, density difference | AMS, ATK, MS | 3 | S | Each is one more grid once isosurfaces work; differences need matching grids |
| Brillouin zone view with the k-path | ATK, AMS, MS | 3 | M | `logic/kpath.py` has the path; the zone is a Voronoi cell of the reciprocal lattice |
| Hydrogen bonds shown in the viewer | MS, Av, HC | 2 | S | Geometric criteria only |
| Movie export | AMS, MS, Av | 2 | S | After animation; a frame sequence is enough |
| Fermi surface | ATK, AMS | 2 | M–L | Dense k-grid plus isosurface in reciprocal space; few users |
| Simulated STM image | MS, ATK, AMS | 2 | M | QE `pp.x` can produce it; needs the slab builder first |

### 4.3 Calculation types and properties

| Feature | Seen in | Attr. | Diff. | Integration notes |
|---|---|---|---|---|
| Fast semi-empirical engine (GFN-xTB) | Qu, Av, AMS, MS (2026, through DFTB+) | 5 | S–M through ORCA, M as an adapter | Planned. ORCA's `XTB2` keyword calls an xtb executable renamed `otool_xtb` beside ORCA. ORCA 6.1 is also reported to have a built-in `Native-XTB2`; confirm on the installed 6.1.1. Hide basis-set and dispersion choices when it is selected. HyperChem's fast methods are AM1 and PM3, not xTB |
| Atomic charges and bond orders | most | 4 | S–M | Start with one named scheme: Mulliken, which ORCA and CASTEP print without being asked (ORCA also Löwdin and Mayer; Hirshfeld must be requested in both). No parser reads them yet. Check the charge sum and atom order. Computed bond orders are results; keep them apart from the editable bonds of §6 |
| More of ORCA: other solvents, MP2 and coupled-cluster single points | AMS, HC | 3 | S–M | Solvation is water only and the families are HF and DFT. Mostly longer choice lists with compatibility rules |
| Relaxed coordinate scan (bond, angle, dihedral) | AMS, HC, MS | 4 | M for 1D in ORCA | ORCA `%geom Scan`, one run. The Z-matrix table is a natural place to choose the coordinate. Keep failed points. A 2D scan needs a surface plot and is a separate feature |
| Transition state search and reaction path (IRC) | AMS, MS, HC | 4 | M–L | ORCA `OptTS` and `IRC`. Guidance is the hard part: one significant imaginary mode, and the path must connect the intended structures. Mode animation first |
| Nudged elastic band between two structures | AMS, ATK, MS | 4 | M–L | Planned. ORCA `NEB-TS`, QE `neb.x`. The sample holds one structure; NEB needs two with the same atom order |
| Conformer search | AMS, MS, HC, Av | 4 | M | CREST as an external program, or RDKit embedding followed by xTB ranking. Needs run records to show an ensemble |
| NMR | AMS, MS, HC | 4 | M | Shieldings, referenced shifts and J couplings are three outputs with different inputs. ORCA for molecules, CASTEP magres for crystals. Shifts need a reference compound |
| Phonon dispersion, phonon DOS and thermodynamics | MS, ATK, AMS | 5 for crystals | L | Planned in detail (`PLANNED_FEATURES.md` §4.1) |
| Machine-learned potentials (MACE and similar) | AMS, ATK, MS | 4 | M | Planned. Through ASE; brings a heavy optional dependency (PyTorch) |
| Molecular dynamics | AMS, MS, ATK, HC, Qu; Av 2.1 has a short "Dynamics" task | 3 | L | Planned. Fast potentials make useful lengths affordable; QE can also run first-principles MD. Needs trajectory storage and a player |
| Hybrid functionals for crystals | MS, ATK, AMS | 3 | M | See `OTHER_FUNCTIONALS.md` |
| DFT+U and starting moments per site | MS, ATK, AMS | 4 | M | See `PLANNED_FEATURES.md` §4.2; moments belong in the sample model |
| PBEsol for QE | — | 3 | S | Merge or redo branch `PBEsol`. A method report must print the functional the pseudopotentials state, not the GUI label |
| Elastic constants and equation of state | MS, ATK, AMS | 3 | M | An engine-independent driver: strain the cell, run, fit. Needs run records |
| Optical spectra of solids (dielectric function, absorption) | MS, ATK, AMS | 3 | M | QE `epsilon.x`; CASTEP spectral task |
| Excited-state extras: natural transition orbitals, emission, vibronic band shapes | AMS | 3 | M | ORCA has all three; orbitals need isosurfaces first |
| Reaction energies across several species | AMS, MS | 3 | M | Balanced stoichiometry and the same method for every species; needs run records |
| Work function and potential profile of a slab | MS, ATK | 3 | M | After the slab builder; QE `pp.x` and `average.x` |
| X-ray absorption spectra | AMS, MS | 3 | M | Planned (§4.6 there) |
| Polarisability and hyperpolarisability | AMS, MS | 2 | S–M | Depends on the method and on which tensor is asked for |
| Energy decomposition and fragment analysis | AMS | 2 | L | ORCA's LED and ETS-NOCV are partial equivalents and need fragments in the sample |
| COSMO-RS solvent properties | AMS, MS | 2 | M | ORCA 6 can call openCOSMO-RS; small audience |
| QM/MM | AMS, MS, HC | 2 | L | Needs region selection, force-field typing and large-system handling |
| Classical force-field simulations as a main method | MS, AMS, ATK, HC | 2 | L | A different product; use force fields only for clean-up |
| Electron transport (NEGF) | ATK, AMS (BAND) | 1 | XL | No engine in the present set does it well |
| Docking, QSAR | HC, MS | 1 | L | Outside the scope of an electronic-structure front end |

### 4.4 Running and managing jobs

| Feature | Seen in | Attr. | Diff. | Integration notes |
|---|---|---|---|---|
| Input preview and "Save inputs", read-only | Av, AMS, MS, ATK | 5 | S | `input_files()` returns what `job.py` writes, so preview and save are the run with the runner skipped. Separate input generation from the executable checks in `Job._prepare`. Cover every file: ORCA's second input, QE's steps, CASTEP's seed pairs. Name pseudopotential files that are referenced but not copied |
| Run an input edited by hand | Av | 3 | M | Wanted, but not at first (§7): the edit breaks the link between the Method page and the result. The run record marks such a run as edited and keeps the inputs as run |
| Searchable output of a run on the Summary page | most | 4 | S | Summary → Output is an empty rectangle; the live log is on the Method page |
| Parallel local runs | most | 5 | S CASTEP, S–M ORCA, M QE | Planned. CASTEP: enable the Cores field; `environment()` already sets the OpenMP and OpenBLAS threads. ORCA: `%pal`, the full executable path and memory per process. QE: an MPI launcher, checked per build. Test that Stop leaves no child processes |
| Reopen EasyQM's own runs | AMS, MS, Qu | 5 | M | §4.0 |
| Import of output folders made elsewhere | Av, AMS | 4 | M | Planned. Only CASTEP's reader takes a folder, and it expects EasyQM's seed names; ORCA and QE read the log. Offer a read-only, partial import when the input cannot be recovered |
| Comparison of runs: table and overlays | AMS, MS, ATK | 5 | M–L | After run records. Distinguish a run, its steps, and its frames or scan points |
| Quality presets (coarse / medium / fine) across cutoff, k-points and convergence | MS, AMS | 4 | S | CASTEP's basis precision is one such control. QE takes cutoffs from a file; add an override |
| Convergence study for cutoff and k-points, plotted | ATK, MS | 4 | M | Planned. A loop of single points comparing energy per atom and forces; needs run records |
| Remote runs over SSH, with a batch queue | AMS, MS, ATK, Qu (ssh) | 4 | L | Planned. The runner is the only class that starts a process, which helps |
| Jobs that survive closing the application | AMS, MS, ATK | 4 | M–L | Three separate things: watching a surviving process, restarting an interrupted calculation, reusing a checkpoint. The runner starts each step itself and the job stops on quit, so detaching one process does not continue the workflow |
| Local queue: run jobs one after another | AMS, MS, ATK | 3 | S | After run records |
| Scripting | ATK, AMS, MS, Av, Qu | 3 | S–M | `workspace.py` already has about twenty typed, validated actions for the assistant. Exposing them to users (a console or a module) is the cheapest route |
| Command palette: fuzzy search over all actions | Qu | 3 | S–M | Could list the same actions as the scripting row |
| Engine adapters as plugins | Av | 3 | M | `engines/base.py` is a clean interface, but registration, engine identifiers in projects and option storage are involved too. Wait until two real extensions exist |
| Batch runs over many structures with a results table | MS, AMS, ATK | 3 | L | After run records and scripting |
| Run time and memory estimate before starting | MS, ATK | 2 | M | Hard to make reliable; a dry run for the k-point and plane-wave counts is the honest version |
| Graphical workflow builder | ATK | 2 | XL | Technique presets and the assistant give most of the benefit for far less |

### 4.5 Results and analysis

| Feature | Seen in | Attr. | Diff. | Integration notes |
|---|---|---|---|---|
| Export of curves (CSV), structures (CIF, XYZ) and results (JSON) | most | 5 | S for one, M for all | Planned. The Export panel is empty. Export the **run's** geometry, which differs from the sample once an optimisation is applied or the user edits. Include units, spin channel, energy reference and broadening |
| Unit switching (eV, Eh, kJ/mol, kcal/mol; cm⁻¹, meV, THz; nm) | most | 4 | S | Planned. Results are stored in fixed units, so this is display only |
| Warnings on doubtful results | AMS, MS | 4 | S | Partly present: tiles show optimisation convergence and imaginary modes. Add unconverged SCF, changed settings and incomplete steps |
| Report with the method paragraph and citations | AMS, MS | 4 | M | Planned. Needs the run record, so that it describes what ran |
| Overlay of several computed spectra or curves | AMS, MS, ATK | 4 | M | After run records |
| Overlay of measured data | AMS, MS | 4 | M | Planned (§3.1 there) |
| Atomic masses and isotopes | — | 4 | S | A table in `elements.py`. Needed by the next row, by isotopes and by mode vectors |
| Thermochemistry at a chosen temperature and pressure, recomputed without a new job | AMS, MS | 3 | M | Needs masses, the rotational symmetry number, electronic degeneracy, a standard state and a rule for low and imaginary modes. Molecules only: Γ modes do not give the thermodynamics of a crystal |
| Structure overlay and RMSD between two geometries | Qu, MS, AMS | 3 | S–M | Kabsch fit and a ghost structure for the same atom order. Different orderings and periodic images are a larger problem |
| Simulated powder diffraction pattern | MS, ATK | 3 | M | Planned; could come from EasyDiffraction's calculators |
| Reaction profile diagram | AMS | 2 | M | After reaction energies |
| Trajectory analysis (radial distribution, mean-square displacement) | MS, AMS, ATK | 2 | M | After MD |

## 5. Delivery order

Ordered by dependency first, then by attractiveness against effort. The sizes are the
judgements of §4; nothing here has been timed.

**Step 1 — projects that can be trusted and reopened**

1. Project restores sample, method, options and calculations (M).
2. Run record and saved results per run folder (S–M).
3. Completion checked per step for ORCA and QE (S).
4. Reopen an earlier run; partial and out-of-date labels (M, S).

**Step 2 — finish what is on screen** (S each unless noted)

5. Input preview and "Save inputs", read-only.
6. Summary → Output.
7. Cores for ORCA and CASTEP together, then QE (S–M, S, M).
8. "Save structure as…"; export of one curve and of the run's geometry; viewer image.
9. Unit switching; broadened spectra.
10. Enable the ruler button; element choice and replacement.
11. Mulliken charges parsed and shown (S–M).

**Step 3 — everyday editing and seeing**

12. Copy and paste, selection by element, clash check (S each).
13. Undo and redo (M).
14. Atomic masses (S); mode vectors and animation for ORCA and CASTEP together, then QE
    (S–M, M). ORCA needs a reader for the `.hess` file in the run folder.
15. Optimisation movie for ORCA and CASTEP together, then QE (M, S, M); orbital level
    diagram with both spins (S–M).
16. A few more formats through ASE (S).

**Step 4 — two complete workflows, used to judge the rest; the molecule one first**

* *Molecule*: get a structure (file, SMILES or small edits), clean it up, optimise it with
  xTB and then DFT, inspect the modes, export. This needs clean-up (S–M), xTB through ORCA
  (S–M) and SMILES import (M).
* *Crystal*: check the pseudopotentials, converge cutoff and k-points, compare energy per
  atom, run bands or Γ phonons, export. This needs quality presets (S), the convergence
  study (M) and comparison of runs (M–L).

**Step 5 — the large pieces, chosen after step 4**

Molecules first: orbital and density isosurfaces, starting with ORCA (L); scans, then
transition states and NEB (M, M–L, M–L); the draw tool with fragments (L); running a
hand-edited input (M). Then crystals: phonon dispersion (L); slab builder and what follows
it (M). For both: remote runs and surviving jobs (L). Build trajectory and grid storage once,
before the second viewer that needs it.

**Not recommended:** electron transport, docking and QSAR, a graphical workflow builder,
classical simulation as a main method, polymer and biopolymer builders. Each is the core of
another product. I have no estimate for them; the judgement is about audience and
maintenance, not a measured cost.

## 6. Design consequences

* **Save the workspace and the record of each run separately.** The workspace (sample,
  method, options) is editable. A run record is fixed once written: inputs, versions,
  resolved settings, step status, the geometry it started from. History, comparison,
  reports, import and "duplicate with changes" all read records. Run folders already exist;
  the record and the saved results are missing.
* **A run contains steps, and a step may contain frames or scan points.** Decide these three
  levels before scans, movies and NEB each invent their own.
* **Large results are loaded from the run folder on demand.** `read_results` already takes
  the folder; what is missing is folder-aware ORCA and QE readers and a way to name and
  load grids, vectors and trajectories without parsing them every time.
* **Bonds must become data.** Drawing, fragments, hydrogens and SMILES import need bonds
  with orders in the sample. Distance-based bonds remain the fallback for crystals and
  loaded XYZ files. Computed bond orders are a result and stay separate.
* **The sample format should change once.** Bonds, isotopes, starting moments and
  occupancies arrive from different features; put the fields in the first project format
  that stores atoms.
* **The licence limits the dependencies.** EasyQM is BSD-3. RDKit (BSD) and ASE (LGPL) can
  be imported as optional extras. Open Babel (GPL-2) could only be run as a separate
  program, so in-process chemistry uses RDKit, as an optional extra (decided, §7).
* **New dependencies stay optional**, as `llm` and `voice` are: `build` (RDKit), `formats`
  (ASE), `isosurfaces` (scikit-image), `mlp` (ASE with a potential).

## 7. Decisions and open questions

Decided on 20 December 2026:

* **Molecules come first.** In step 4 the molecule workflow is built before the crystal
  one, and in step 5 the molecule pieces (isosurfaces from `orca_plot`, scans, the draw
  tool) come before the crystal ones. Where a step-2 or step-3 item is split per engine,
  ORCA is no longer last: do it alongside CASTEP even where CASTEP is cheaper.
* **Hand-edited inputs will be run, but not at first.** Preview and save are read-only to
  begin with. Because running an edit is wanted later, the run record must from the start
  say whether the inputs were generated or edited, and keep the inputs as run.
* **RDKit is an optional dependency** (the `build` extra). Clean-up, SMILES import and
  hydrogens use it; without it those controls are hidden or disabled with a reason.

Still open:

* **Should the scores be tested?** A short session with a few intended users on the
  current build would settle more of the ordering than further comparison.
* **How long do real jobs take on one core here?** No timing has been made. One CASTEP
  and one ORCA frequency job would show how urgent parallel runs are.

## 8. Changes after review

Accepted from the reviews:

* The reliability layer (§4.0) and its place at the front of the order. The earlier text
  said "one job per project"; in fact there are numbered run folders but no saved state.
* Corrections to §3: QE offers PBE only in this checkout; three display styles exist;
  the ruler button is disabled; Summary → Output is empty; results can already be read
  from the run folder (CASTEP); fixing a selection works; no atomic masses.
* Qurcuma identified, and its row rewritten from its README. The claim that no other
  package has an assistant is withdrawn. Conformer search, docking, atom reordering and
  trajectory analysis are no longer attributed to it.
* Avogadro 2.1 has a Dynamics task; AMS BAND has NEGF in its GUI; HyperChem's fast methods
  are AM1 and PM3. All three checked against the vendors' pages.
* Efforts split per engine (parallel runs, animation, movie, import, export) and per scope
  (scans, formats). Thermochemistry raised from S to M. Scripting lowered to S–M.
* New rows: element choice and replacement, copy and paste, selection by element, clash
  check, "Save structure as…", ruler button, command palette, more ORCA methods and
  solvents, PBEsol for QE, atomic masses.
* The effort scale is anchored on examples; the scores are stated to be judgement; the
  unsupported "toy systems" and cost-comparison sentences are removed.

Not accepted, or accepted in part:

* *"There are no ORCA or QE output fixtures in `tests/data`"* (DS). There are nine. The
  point that ORCA and QE read the log only is right and is in §3.
* *"`dynmat.x` prints no eigenvectors by default; enable `q2q`"* (DS). dynmat.x writes
  frequencies and mass-scaled displacements to `dynmat.out` by default, and there is no
  `q2q` program. QE is still M, because its reader does not open the run folder.
* *Product, version, module and source for every "Seen in" entry* (GPT). Not done for the
  83 original rows; it would be a research task of its own. Instead "all" became "most",
  the column is labelled unverified, and the entries the reviews disputed were checked.
* *Clean-up down to attractiveness 4 because it needs bonds with orders* (DS). Kept at 5:
  RDKit can perceive bonds from coordinates and GFN-FF needs none. The dependency is noted.
* *"The blanket claim about default charges is wrong"* (GPT). Narrowed, not withdrawn:
  Mulliken is printed by default in both codes; Hirshfeld is not.
* ORCA's `Native-XTB2` (GPT) is recorded as reported, not confirmed: the manual page was
  only partly retrievable.
