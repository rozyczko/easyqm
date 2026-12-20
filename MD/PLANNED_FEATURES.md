# EasyQM — planned features for scattering-facility users

*What the application needs before an instrument scientist at a neutron or X-ray facility
would reach for it. Based on the code as of November 2026 (branch `voice_chat`).*

---

## 1. Summary

EasyQM today is a competent front end for electronic-structure calculations: it ends at
energies, geometries, Γ-point frequencies, UV-Vis sticks, bands and DOS. An instrument
scientist does not want any of those for their own sake. They want **the signal their
instrument measures, in the instrument's units, drawn on top of the measured data**.

The gap is therefore mostly the "last mile" between a converged calculation and an
observable, plus a handful of sample-description features that scattering samples need
(isotopes, magnetism, disorder) and the practical means to run realistic jobs (parallel,
remote, or computed elsewhere and imported).

The fit differs sharply by technique, and the plan should follow it:

| Technique | Fit with ab initio QM | What EasyQM should aim to deliver |
|---|---|---|
| INS (vibrational, phonons) | Excellent — the classic use case | Simulated S(Q,ω) and neutron-weighted spectra per instrument |
| Diffraction (neutron, X-ray) | Good | Structure validation, H positions, ADPs, magnetic ground state, simulated patterns |
| X-ray spectroscopy (XANES, XES) | Good | Edge spectra from ORCA / Quantum ESPRESSO |
| INS (magnetic) | Indirect | Exchange constants handed to a spin-wave code |
| QENS | Indirect — needs dynamics, not statics | Barriers and jump geometry now; MD and trajectory hand-off later |
| SANS, reflectometry | Marginal — wrong length scale | Scattering length densities and contrast; nothing more |

The five things that matter most, in order:

1. **Overlay of measured data** on every computed curve (§3.1).
2. **Export** — the Export, Units and Report panels of the Summary page are empty (§3.2).
3. **Phonons beyond Γ, with eigenvectors and isotopes**, feeding a simulated INS spectrum (§4.1).
4. **Import of calculations run elsewhere**, and parallel or remote runs (§3.3, §3.4).
5. **A CASTEP adapter**, which the design promised and facility users will expect (§3.5).

## 2. Where the application stands

Checked against the code, not the design document:

| Area | Present | Missing |
|---|---|---|
| Engines | ORCA (molecules), Quantum ESPRESSO and CASTEP (crystals, chosen by a click on the card) | PSI4 from the design; any fast method |
| Calculations | Single point, optimisation, frequencies, excited states (ORCA), bands, DOS (QE) | Phonon dispersion, MD, transition states, NMR, anything magnetic |
| Phonons | Γ only (`ph.x` + `dynmat.x`); `Mode` holds frequency, IR and Raman intensity | Eigenvectors, q-points, force constants; Raman is refused for QE |
| Sample | CIF and XYZ; `Atom` has label, element, position, fixed flag | Other formats, isotopes or masses, site moments, occupancies |
| Magnetism | Collinear, total moment fixed from the multiplicity (`tot_magnetization`) | Per-site starting moments, antiferromagnets, DFT+U, non-collinear |
| Running | Local, one core (`RunSettings.cores`: "serial runs only in PoC1") | MPI, remote submission, import of finished outputs |
| Summary | Stat tiles, result cards, band and DOS plots, raw output | Export, unit switching and the report are empty placeholders |
| Experimental data | — | No way to load or display a measurement |

## 3. Cross-cutting features

These serve every technique and should come first; most technique features depend on one
of them.

### 3.1 Measured data next to the calculation

Load a reduced data set and draw it on the same axes as the computed curve. This single
feature changes the application from a calculator into an analysis tool.

* Formats: two- and three-column ASCII (x, y, e), Mantid-saved NeXus (`.nxs`), `.xye` for
  diffraction. Reading through `scipp`/`scippneutron` or `h5py` keeps it Mantid-free.
* Per-overlay controls: scale, vertical offset, energy shift, optional flat or linear
  background. No fitting in the first version — a visual comparison is the point.
* A simple agreement figure (e.g. peak-position table: computed mode ↔ nearest measured
  peak) so that mode assignment, the commonest INS task, is assisted.
* The overlay belongs to the project, so reopening restores it.

### 3.2 Export, units and report

The panels exist but are empty. Needed:

* **Units**: meV must be selectable everywhere a frequency or energy transfer appears
  (neutron users think in meV, optical spectroscopists in cm⁻¹, phonon theorists in THz);
  Å⁻¹ for Q; eV for electronic levels.
* **Export of results**: every plotted curve as ASCII and CSV; final structure as CIF (with
  space group) and XYZ; results as JSON.
* **Export for downstream codes** — the hand-offs that make the app useful without
  reimplementing other people's physics:

  | Target | Used for | What to write |
  |---|---|---|
  | EasyDiffraction, GSAS-II, FullProf | Refinement starting model | CIF, optionally with computed ADPs |
  | AbINS (Mantid) | Incoherent INS spectra | A phonon file in a format AbINS loads (to be confirmed per engine) |
  | Euphonic | Coherent S(Q,ω), dispersion, DOS | Force constants (phonopy or CASTEP format) |
  | MDANSE | QENS and INS from MD | Trajectory |
  | SpinW, Sunny | Spin waves | Magnetic structure and exchange constants |
  | SasView, EasyReflectometry | SANS, reflectometry models | Scattering length densities |

* **Report**: HTML/PDF with the method section written out (code, version, functional,
  pseudopotentials, cutoffs, k-points) and the citations each calculation requires. Facility
  users are routinely asked for exactly this paragraph by the users they support.

### 3.3 Import of finished calculations

"Open an output folder" for ORCA, Quantum ESPRESSO, CASTEP and phonopy results that were
run elsewhere. Instrument scientists receive calculations from user groups and from
facility theory teams far more often than they launch their own; with import, everything
in §4 works for them without an engine installed. The parsers already exist for two
engines, so this is mostly a new entry point. The design document already flags it
("load existing output folders") as the answer to the licensing problem.

### 3.4 Running realistic jobs

A phonon calculation on a molecular crystal is not a one-core job.

* **Parallel local runs**: MPI launch for QE, `%pal` for ORCA; the cores field already exists.
* **Remote submission** over SSH to Slurm, with templates per cluster (each facility has
  one: SCARF at ISIS, the DMSC cluster at ESS, and so on). Submit, poll, fetch, parse —
  the runner is already the only class that knows how a job starts.
* **Job survival**: a job must outlive the GUI and be re-attached on restart.
* **Cost estimate and convergence helper**: a guided cutoff / k-point convergence scan,
  with the result plotted. Non-specialists have no feel for these numbers, and phonons
  punish under-converged settings with imaginary modes.

### 3.5 Engines

* **CASTEP** — first priority. It is free to academics, the default at ISIS, and its
  `.phonon` and `.castep_bin` files are read directly by AbINS and Euphonic, so the INS
  chain is shortest through it. It also brings NMR and Raman for crystals. The adapter is in
  place (single point, optimisation, Γ phonons with IR, bands, DOS; `ADD_CASTEP_DESIGN.md`);
  next are phonon dispersion and the `.phonon` / `.castep_bin` export.
* **A fast engine for quick answers** — xTB / DFTB+ for molecules, and a universal
  machine-learned potential (e.g. MACE-MP through ASE) for crystals. During beamtime the
  question is "which peak is which, roughly, in ten minutes", not "what is the converged
  PBE answer by next week". This also makes MD (§4.3) affordable.
* **phonopy as a driver** for finite-displacement phonons. It makes phonon dispersion
  available from *any* engine that returns forces, and its output is a common currency for
  the downstream codes above.
* **VASP, CP2K** — later, on demand; many user groups arrive with VASP outputs, so import
  (§3.3) may matter more than running it.

### 3.6 Sample description

* **Isotopes** per atom or per element — at minimum H/D. This is the most important
  missing field: deuteration is the main contrast tool in neutron scattering, and it only
  changes masses, so spectra for a deuterated sample can be regenerated from an existing
  force-constant calculation in seconds.
* **Structures as they come from diffraction**: CIFs with partial occupancies, disordered
  sites and missing hydrogens are the norm, and none of them can be computed as they stand.
  A helper is needed that detects them and builds an ordered model (choose a component,
  add hydrogens, build an ordered supercell).
* **More formats** through ASE as the design intended (POSCAR, CASTEP `.cell`, PDB, mol2),
  and magnetic CIF.
* **Fetch by identifier** from the Crystallography Open Database and the Materials Project.
* **Magnetic moments per site** (§4.2).

### 3.7 Instrument awareness

A small library of instrument descriptions — energy range, the Q–ω trajectory or
coverage, a resolution function — selected from a combo box. "Show me this as TOSCA would
see it" is the natural request. Start with the indirect-geometry vibrational
spectrometers (TOSCA, VISION, IN1-LAGRANGE, VESPA), where the description is one curve;
direct-geometry and triple-axis instruments need incident energy and chopper settings and
can borrow resolution models from Euphonic / PyChop. Diffractometers need only a
wavelength or TOF range and a peak-shape width.

### 3.8 Workflow presets and the assistant

Technique-named presets on the Calculations page — "INS spectrum of a molecular crystal",
"Hydrogen positions for a diffraction structure", "Methyl rotation barrier" — that tick the
right calculations and set safe options (tight optimisation before phonons, fixed
occupations for insulators). The LLM assistant already changes the workspace through
tools; teaching it these recipes and the technique vocabulary is cheap and suits users
who know their instrument but not DFT.

Related: **trust indicators** on results — imaginary modes, unconverged SCF or geometry,
acoustic-sum-rule violation, under-converged k-points — stated plainly on the Summary page.

## 4. Per technique

### 4.1 Inelastic neutron scattering — vibrational

The strongest case for the application, and the place to be best.

**Foundation (schema and engine):**

* Store **eigenvectors** with each mode; `Mode` has none, and nothing downstream is
  possible without them. This also enables the "animate mode" feature the design describes.
* **Phonons through the Brillouin zone**: for QE, `ph.x` on a q-grid followed by `q2r.x`
  and `matdyn.x`; or finite displacements via phonopy. Store the **force constants** — they
  are the reusable result from which everything below is regenerated without new DFT.
* New calculation type **Phonon dispersion / phonon DOS**, with a plot beside the
  electronic bands (the k-path code in `logic/kpath.py` is reusable as it is).
* Raman for crystals (QE `ph.x` with `lraman`, or CASTEP), since Raman and IR are the
  complementary data sets INS is always compared with.

**Observables:**

* **Incoherent INS spectrum** for hydrogenous and molecular samples: neutron-weighted
  S(Q,ω) along the instrument's trajectory, with Debye–Waller factors, overtones and
  combinations (at least to second order — the fundamentals alone do not resemble a TOSCA
  spectrum), at the sample temperature. Delegate to AbINS where possible rather than
  reimplementing.
* **Per-atom and per-species contributions**, selectable — the reason people simulate INS
  at all is to say which atoms move in which peak.
* **Coherent S(Q,ω)** for single crystals along a chosen Q path and **powder-averaged
  maps** for direct-geometry spectrometers, via Euphonic, with resolution broadening.
* **Neutron-weighted generalised DOS** for comparison with powder data.
* **Mode assignment table**: frequency (cm⁻¹ and meV), symmetry label, dominant atoms,
  IR / Raman / INS activity, with the animation one click away.
* **Isotope substitution** re-run from stored force constants (§3.6).

**Later:** molecules from ORCA (isolated-molecule INS is a legitimate first approximation
and needs only the Hessian); temperature effects from MD via the velocity autocorrelation
function; anharmonic corrections.

### 4.2 Diffraction (neutron and X-ray, powder and single crystal)

Here the calculation supports a refinement rather than replacing it.

* **Hydrogen positions**: an optimisation preset that fixes the cell and the heavy atoms
  from the X-ray structure and relaxes hydrogens only. This is one of the commonest
  reasons a crystallographer runs DFT. Needs "fix by element" on top of the per-atom flag.
* **Structure comparison**: computed versus experimental cell and positions, as a table
  and an overlay in the viewer, with RMSD. Flag symmetry lowering during optimisation and
  offer symmetry-constrained relaxation.
* **Simulated powder pattern** of the input and optimised structures for neutrons
  (constant wavelength and TOF) and X-rays, overlaid on data (§3.1). Not a refinement —
  the CIF goes to EasyDiffraction for that, ideally with one button, as a sister
  EasyScience application.
* **Atomic displacement parameters** from the phonons (U_iso, U_ij, thermal ellipsoids in
  the viewer) at the measurement temperature, to compare with refined values and to seed
  refinements of hydrogen ADPs that data cannot determine.
* **Magnetic structures**: per-site starting moments, antiferromagnetic arrangements over
  a magnetic supercell, DFT+U, then the computed site moments and the energy ranking of
  candidate orderings. Later, non-collinear moments with spin–orbit coupling. Import and
  export magnetic CIF. The present "multiplicity fixes the total moment" model cannot
  describe an antiferromagnet at all.
* **Pressure**: target pressure for variable-cell relaxation, and a pressure scan giving
  cell parameters, enthalpy and an equation-of-state fit — direct support for
  high-pressure beamlines. In QE this is one keyword.
* **Total scattering**: pair distribution function G(r) with neutron or X-ray weights,
  from a static structure with phonon-derived broadening or from MD.
* **Later**: X-ray structure factors and deformation density from the DFT density
  (charge-density studies); spin density and magnetic form factors for polarised neutron
  diffraction; thermal expansion by the quasi-harmonic approximation; elastic constants.

### 4.3 Quasielastic neutron scattering

QENS measures stochastic motion on picosecond-to-nanosecond scales. A static calculation
does not produce a QENS spectrum, and the document should not pretend otherwise. There are
two honest contributions.

**From static calculations (near term):**

* **Rotational and translational barriers**: relaxed torsional scans (methyl, ammonium,
  ammine rotors) and nudged-elastic-band paths for hopping ions and protons. Outputs: the
  barrier, to compare with the Arrhenius activation energy from QENS linewidths, and the
  rotational potential, from which tunnelling splittings and librational energies follow
  for comparison with high-resolution and INS data.
* **Jump geometry**: the sites and jump distances from the optimised structure, turned
  into the **elastic incoherent structure factor** of the standard jump models (two-site,
  three-site, jump over N sites on a circle) and the Q-dependence of Chudley–Elliott
  linewidths. These are the model inputs a QENS analyst otherwise guesses.
* Transition-state search is already in the design's calculation table; NEB belongs
  beside it.

**From molecular dynamics (medium term):**

* A **Molecular dynamics** calculation type (thermostat, temperature, time step, length),
  realistic only with a fast engine (§3.5); ab initio MD reaches tens of picoseconds,
  enough for fast rotors and the vibrational DOS but not for slow diffusion.
* Trajectory analysis: mean-square displacement and diffusion coefficient, velocity
  autocorrelation and its spectrum, intermediate scattering function I(Q,t), and
  incoherent / coherent S(Q,ω) convolved with instrument resolution. Hand off to MDANSE
  first; build in only the simplest (MSD, VACF).
* The mean-square displacement versus temperature also serves **elastic fixed-window
  scans**, the first measurement of most QENS experiments.

### 4.4 Inelastic neutron scattering — magnetic

* **Exchange constants** by total-energy mapping: enumerate collinear spin configurations
  in a supercell, compute energies, fit a Heisenberg model, report J_ij with the
  configurations used. Depends on the magnetic sample model of §4.2.
* **Export to SpinW / Sunny** for the spin-wave spectrum; do not reimplement linear
  spin-wave theory.
* Single-ion anisotropy and crystal-field levels are possible for molecules through ORCA's
  multireference methods, but this is specialist work — offer it only through the
  engine-specific free-text block until there is demand.

### 4.5 Small-angle scattering and reflectometry

Quantum chemistry operates three orders of magnitude below the length scales SANS probes.
The useful contribution is small and should stay small:

* **Scattering length density calculator** — neutron and X-ray, from formula and density,
  with the density taken from the computed cell or a molecular volume; with deuteration
  level, exchangeable-hydrogen handling and the solvent **contrast match point**. Trivial
  to build on the isotope and cross-section tables that INS needs anyway, and used daily
  by SANS and reflectometry scientists.
* **Magnetic SLD** from computed moments, for polarised SANS and polarised reflectometry.
* **Debye-formula I(Q)** for a molecule or cluster from its atomic coordinates, for the
  wide-angle end of a SANS/SAXS curve.

Anything beyond this (form-factor fitting, coarse-grained models) belongs to SasView.

### 4.6 X-ray spectroscopy

The facility brief includes X-rays, and here QM is again a direct fit:

* **XANES / XAS**: core-level TD-DFT in ORCA for molecules (element and edge selection,
  orbital window — the excited-states options already have the orbital-window fields);
  `xspectra.x` for crystals in QE. Plot with edge alignment shift and broadening, overlaid
  on data.
* **X-ray emission and core-level shifts** (XES, XPS) as follow-ons.
* **Inelastic X-ray scattering** from phonons reuses the whole coherent chain of §4.1 with
  X-ray form factors in place of neutron scattering lengths.
* **Projected DOS** (QE `projwfc.x`) — needed to interpret any of these, and photoemission.

### 4.7 Worth noting, not planned

* **Muon spectroscopy**: muon stopping-site searches are an established DFT workflow at
  facilities with muon sources, and would reuse the optimisation machinery.
* **NMR** is already in the design's table and is the usual companion of diffraction for
  "NMR crystallography".

## 5. Suggested order

Ordered by value per unit of effort, with dependencies respected. Effort is a rough
relative size: S (days), M (a few weeks), L (a month or more).

**Phase 1 — make the present results usable**

| Feature | Serves | Effort |
|---|---|---|
| Units (meV, cm⁻¹, THz, eV) and curve / structure / JSON export | all | S |
| Measured-data overlay | all | M |
| Import of finished ORCA and QE output folders | all | S |
| Parallel local runs | all | S |
| Isotopes on atoms; neutron and X-ray cross-section tables | INS, SANS, diffraction | S |
| SLD and contrast-match calculator | SANS, reflectometry | S |
| Trust indicators on the Summary page | all | S |

**Phase 2 — INS and diffraction, the two strong cases**

| Feature | Serves | Effort |
|---|---|---|
| Eigenvectors in the results schema; mode animation | INS | S |
| Phonon dispersion and DOS (QE q-grid, then phonopy); stored force constants | INS, diffraction | L |
| Incoherent INS spectrum with instrument presets (via AbINS) | INS | M |
| Coherent and powder S(Q,ω) (via Euphonic) | INS | M |
| CASTEP adapter | INS, diffraction | L |
| Hydrogen-position preset; structure comparison; CIF hand-off to EasyDiffraction | diffraction | M |
| Simulated powder pattern | diffraction | M |
| ADPs from phonons | diffraction | S, after phonons |
| Site moments, antiferromagnets, DFT+U | diffraction, magnetic INS | M |
| Pressure and equation of state | diffraction | S |
| Disorder / partial-occupancy helper for experimental CIFs | all crystals | M |

**Phase 3 — reach**

| Feature | Serves | Effort |
|---|---|---|
| Remote submission (SSH + Slurm), re-attachable jobs | all | L |
| Fast engines: xTB, machine-learned potential through ASE | all, enables MD | M |
| Torsional scans and NEB; EISF and jump-model output | QENS | M |
| Molecular dynamics; MSD and VACF; MDANSE hand-off | QENS, INS | L |
| XANES (ORCA, then QE) and projected DOS | X-ray spectroscopy | M |
| Technique presets and assistant recipes | all | S, ongoing |

**Phase 4 — specialist**

Exchange constants and spin-wave hand-off; pair distribution functions; quasi-harmonic
thermal expansion; structure factors and charge density; non-collinear magnetism; muon
sites.

## 6. Design consequences

A few of these features bend the present architecture, and are better decided early:

* **Results need arrays, and a file format.** Eigenvectors, force constants and
  trajectories do not belong in the present dataclasses-from-stdout model; `parse()` takes
  the output text only and will have to take the run folder. HDF5 beside `project.json` is
  the obvious container.
* **A post-processing layer between engines and the Summary page.** Spectra from force
  constants, patterns from structures and SLDs from formulae are engine-independent and
  re-run in seconds when a temperature, isotope or instrument changes. They should be a
  third kind of object — neither an engine adapter nor a result — so that changing the
  instrument does not mark the DFT stale.
* **The five-step workflow has no place for the experiment.** EasyApp's original
  *Experiment* step was renamed *Calculations*. Measured data and the instrument choice
  need a home: either a group on the Summary page, or a restored sixth step. The Summary
  sidebar is the smaller change.
* **The sample model needs per-atom extras** (isotope, starting moment, occupancy) that
  flow into every adapter; adding them once, together, avoids three migrations of
  `project.json`.
* **Dependencies should stay optional**, following the `llm` and `voice` extras: `ins`
  (euphonic, phonopy), `md`, `nexus`. Mantid in particular is too heavy to require, so the
  AbINS route should be a file hand-off unless Mantid is already installed.

## 7. Open questions

* Which facility is the first audience? It decides the first engine (CASTEP at ISIS),
  the first instrument presets and the first cluster template.
* Hand-off or built-in for INS spectra? Writing files for AbINS and Euphonic is cheap and
  correct; an in-app spectrum is what users will actually want to see. Calling Euphonic as
  a library gives both for the coherent case; the incoherent case needs a decision.
* Which formats does AbINS accept for each engine in its current release? The QE route in
  particular should be verified before §4.1 is scheduled.
* Is fitting ever in scope (scaling a computed spectrum to data, refining a frequency
  scale factor), or does EasyQM stay a simulator and leave fitting to the other EasyScience
  applications?
