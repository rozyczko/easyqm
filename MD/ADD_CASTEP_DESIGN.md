# Adding CASTEP as an engine

Status, 2026-11-27: decisions confirmed by the owner. Steps 1 to 3 of section 8 are
implemented (shared code, adapter, frequencies, bands and DOS), with the step-4 corrections to
what the assistant is told; the `set_engine` tool and engine options through the chat remain.
Checked end to end through the backend on CASTEP 26.11; test fixtures from real runs are in
`tests/data/castep`. Revised after two reviews
([ADD_CASTEP_REVIEW_CC.md](ADD_CASTEP_REVIEW_CC.md),
[ADD_CASTEP_REVIEW_GPT.md](ADD_CASTEP_REVIEW_GPT.md)); section 11 lists what was taken
from each. Checked against CASTEP 26.11, serial MinGW build `b7f537205`, on two machines
(`D:\CASTEP` for the first draft and the reviews, `F:\CASTEP` for this revision).

## 1. Summary

- CASTEP becomes a third `EngineAdapter`, for crystals only, next to Quantum ESPRESSO.
- **ASE: no**, neither for CASTEP nor as a common layer under ORCA and Quantum ESPRESSO
  (section 3). The adapter writes `.cell` / `.param` and reads CASTEP's files itself.
- Adding CASTEP meets five situations the shared code does not handle yet. Each needs a
  small, engine-neutral change (section 4):

  | Situation (all observed here) | Change needed |
  |---|---|
  | Two engines can now run a crystal | The user picks the engine; today the first usable one is taken |
  | CASTEP's thread count comes from the environment | Adapters can add to the environment of their process |
  | The log goes to `<seed>.castep`, nothing to standard output | The runner follows a log file per step |
  | Exit code is 0 even when the run failed | The adapter judges each step; a failed step ends the job as failed |
  | Bands, DOS and the atom order are in files, not in the log | Results are read from the run folder, not only from the output text |

- Every workflow starts with a ground-state run, seed `job`. Frequencies, bands and DOS
  are further runs that continue from `job.check` (section 5.3).
- The choice lists come from a curated table in the adapter, filtered by what the detected
  executable accepts. Options only CASTEP has (pseudopotentials, basis precision) are in
  the Method page's **Extra controls → Engine-specific (CASTEP)** group, which every
  adapter fills with its own options (section 4.6).
- The pseudopotential library is `Automatic` by default: `C19`, and `NCP19` for a job
  whose frequencies can be computed analytically (section 5.4).
- One adapter function decides how frequencies are computed, from the whole method. The
  input, the note on the Calculations page and the warning all use it (section 5.4).
- The decisions taken are in section 9, the accepted limits in section 10. Nothing is open.

## 2. What was checked on the executable

Every statement in this section was run, not read from documentation. Statements marked
(R) come from the reviews and were run again for this revision where the two reviews
disagreed.

**Installation**

- The executable is `…\mingw_x86_64_gfortran10--serial\castep.serial.exe`. The folder is a
  build tree, not on `PATH`. No `PSPOT_DIR` is set and there is no folder of
  pseudopotential files.
- It does not start as it is: exit code `0xC0000135` (DLL not found). It needs the
  gfortran, OpenBLAS, FFTW, OpenMP and gcc runtime DLLs from `C:\msys64\ucrt64\bin`.
  Decided: they are copied by hand into the executable's folder, and EasyQM does nothing
  about them beyond reporting the failure (section 5.1). **This has not been done yet on
  either machine**; every probe ran with the MSYS2 folder put on `PATH` by hand.
- `castep --version` prints `CASTEP version: 26.11`, `Comms : serial`, and the maths and
  FFT libraries. The build has OpenMP and OpenBLAS.
- `castep --help <keyword>` prints the allowed values of a keyword. `castep --dryrun
  <seed>` checks an input without computing. Both `--version` and `--help` take 0.1 s; a
  dry run takes about 9 s. (R)

**Running**

- `castep job` reads `job.cell` and `job.param` and writes `job.castep`. Standard output
  and standard error stay empty.
- A failed run still exits with code 0. It writes `job.0001.err` with the reason and
  leaves `job.castep` without its closing `Total time` line.
- An `.err` file does not always mean failure. A phonon run that completed and printed
  its results also wrote one (`Error in phonon_LO_analysis: overlap between different
  irreps?`).
- A run with `continuation : job.check` takes the ground state, the geometry, the cell
  and the ionic constraints from the checkpoint, whatever its own `.cell` says.

**Continuation, the point the reviews disagreed on**

| Parent | Child | Result |
|---|---|---|
| Single point, C19, fixed occupations, `nextra_bands 4` | DOS | Completed. `Reading continuation data from model file`. It passed for the first draft, for the CC review and again for this revision on a second machine. It failed in the GPT review with `corrupted GENERAL block`, cause unknown |
| Same | Band structure with `write_checkpoint : none` | Completed; no `.check` written; the four path points, a repeated Γ among them, kept in order |
| Variable-cell optimisation, NCP19 (R) | DOS and bands | Completed; both `.bands` files hold the optimised lattice |
| Optimisation stopped at its step limit | Phonons | Completed, with `WARNING: Ground state wavefunctions … marked as unconverged` |
| Optimisation with one atom fixed | Phonons, no constraints in its own `.cell` | Completed. The log lists the constraints from the checkpoint; all 3N modes are computed |
| Optimisation whose SCF failed (R) | DOS, bands | Each child tried its own SCF and failed too. The chain must stop |

**Frequencies**

| Method | Result |
|---|---|
| NCP19, fixed occupations, PBE, `phonon+efield` | DFPT. Si: 534 cm⁻¹. NaCl: TO modes 185 cm⁻¹ with IR 2.21 (D/Å)²/amu |
| NaCl, same | Two tables for Γ. The first has the TO modes. The second, headed `q->0 along (0 0 1)`, has an `LO` mode at 276 cm⁻¹ |
| NCP19, fixed occupations, D3, `phonon+efield` | Fails: `Can not currently compute second derivatives with this SEDC scheme … (OBS/JCHS/G06/TS) or … finitedisplacement` |
| Same with TS, and with G06 | DFPT, completed |
| C19, `phonon+efield` (R) | Fails: `CASTEP does not currently support USP + TASK=PHONON+EFIELD` |
| C19, smearing, finite displacement | Completed. No IR is computed, but the table still has an `ir intensity` column: numeric zeros for Si with symmetry, blank for Mg, small non-zero numbers (0.0003) for Si without symmetry |
| NCP19, **smearing**, `phonon` and `phonon+efield`, Si | CASTEP does not refuse: DFPT ran in both. For Mg (a metal) DFPT and finite displacement then differ by 4 % (402 / 418 cm⁻¹) |
| NCP19, fixed occupations, **rSCAN** | DFPT ran, but gave 649 cm⁻¹ for Si against 534 with PBE. Not usable |
| Any, forces above `geom_force_tol` | Fails before computing: `Phonon run aborted because of unoptimised geometry`, with `Maximum force \|F\|max = 0.1209 eV/A` in the log |
| Table layout | With symmetry: columns `irrep.`, `ir intensity`, `active`, `raman active`. Without: `Frequency` and `ir intensity` only. `Acoustic sum rule correction < … applied` is printed in both |

**Optimisation**

- Symmetric Si with a fixed cell, and Si with every atom fixed: `WARNING - there is
  nothing to optimise - skipping relaxation`, then `Total time`. No LBFGS lines, no
  `.geom` file.
- A run stopped at `geom_max_iter` prints `LBFGS: WARNING - Geometry optimization failed
  to converge after 2 steps` and still ends with `Total time`. Its final configuration
  block has both `Unit Cell` and `Cell Contents`.
- Each LBFGS iteration prints several `Final energy` lines (trial steps). A variable-cell
  run prints three more before iteration 0, at different cut-offs, for the finite-basis
  correction. `LBFGS: finished iteration N with enthalpy=` and `LBFGS: Final Enthalpy`
  hold the accepted values.
- `job.geom` holds one frame per accepted iteration, in atomic units: energy and
  enthalpy, cell, stress, positions and forces.
- `max_scf_cycles` below 3 and `geom_max_iter` below 2 are rejected when the input is
  read (`MAX_SCF_CYCLES<ELEC_CONVERGENCE_WIN`, `GEOM_MAX_ITER<GEOM_CONVERGENCE_WIN`). (R)

**Atoms, spin, energies**

- CASTEP lists atoms by species, in order of atomic number, keeping the input order
  inside a species. Input `Cl, Na, Cl, Na, …` is listed as Na 1–4, Cl 1–4. Constraints
  address an atom as species and number within the species. Fractional coordinates
  outside 0–1 are kept as written.
- `spin_polarized : true`, `spin : 2` with smearing relaxes to zero spin. With
  `spin_fix : -1` the integrated spin density stays 2.000.
- A cell with an odd number of electrons (one Al atom) is treated as spin-polarised
  unless `spin_polarized : false` is written.
- The `.bands` header of a spin-polarised run has two electron counts (`5.000 3.000`),
  two eigenvalue counts and `Fermi energies` with two values, which differ when the spin
  is held (0.2378 and 0.0925 Ha). The cell is in bohr, the energies in Hartree.
- A `Fermi energy` line is written for fixed occupations too (0.4189 Ha for Si).
- Energy lines: `Final energy =` with fixed occupations; `Final energy, E =`, `Final free
  energy (E-TS) =` and `NB est. 0K energy (E-0.5TS) =` with smearing.
- The log says `Treating system as non-metallic` with fixed occupations and `Treating
  system as metallic` with smearing.

**Functionals, dispersion, pseudopotentials**

- Pseudopotentials are generated on the fly for the chosen functional
  (`Si_NCP19_PBE_OTF.usp`, `Si_NCP19_PBESOL_OTF.usp`). So unlike Quantum ESPRESSO, a
  functional needs no library of its own.
- The libraries `C19`, `NCP19`, `QC5`, `HARD` and `C19MK2` all work, written as one word
  in `%block species_pot`. `--help species_pot` does not list them, so the help text is
  not a source for the library list.
- Dry runs accepted PBE, PBEsol, LDA, rSCAN and HSE06.
- Real runs completed with `sedc_scheme` set to `D3`, `D3-BJ`, `TS`, `MBD*` and `G06`.
- `basis_precision : coarse` sets the cut-off energy from the pseudopotentials, so no
  cut-off table is needed.

**Not checked**

- Raman, finite-displacement or DFPT phonons with spin, cell optimisation ending
  converged, a `PSPOT_DIR` folder of potential files, `castep.mpi`.
- ASE's CASTEP module: ASE is not installed in the `easyqm` environment.

## 3. Should the engines go through ASE?

**Recommendation: no.** [ASE_USE.md](ASE_USE.md) already reached this for ORCA and
Quantum ESPRESSO. CASTEP does not change the answer; it strengthens it.

- **ASE calculators run the process themselves and block.** The job would lose the live
  log, Stop, the step strip and the single runner (design rules 3 to 5 in
  [GENERAL_DESIGN.md](GENERAL_DESIGN.md)).
- **They return energy, forces and stress.** Everything else EasyQM shows would still be
  parsed by the adapter: optimisation trace and criteria, Γ phonons with IR intensities,
  bands, DOS, band edges.
- **They do not know the workflow.** The chain "ground state, then continue from the
  checkpoint for phonons, bands and DOS" is outside what a calculator does.
- **CASTEP's quirks are not hidden by ASE.** The missing DLLs, exit code 0 on failure and
  the meaning of `.err` files would need the same handling.
- **Moving ORCA and Quantum ESPRESSO to ASE would rewrite two working, tested adapters**
  with no change the user can see.

Where ASE can still help, unchanged from [ASE_USE.md](ASE_USE.md):

- Structure import and export (`.cell`, POSCAR, PDB and so on). This is separate work.
- If ASE becomes a dependency for that, its readers for `.bands` and `.phonon` files
  could replace part of the CASTEP parser. The parser here is small, so this is not a
  reason to add ASE now.

## 4. Changes to the shared code

These are engine-neutral. ORCA and Quantum ESPRESSO keep their behaviour through the
defaults.

### 4.1 Choosing the engine

Today [method.py](../src/EasyQM/Backends/Py/method.py) makes the first adapter that can
run the sample the active one. With CASTEP that would always be Quantum ESPRESSO, and
CASTEP's path could never be configured, because "Configure paths…" acts on the active
engine.

- The adapters become `[ORCA, Quantum ESPRESSO, CASTEP]`.
- `Method` keeps a preferred engine per kind of sample (molecule, crystal), stored in
  `QSettings` beside the executables. A stored name that matches no adapter, or an engine
  that cannot run that kind, is ignored.
- **At start-up and when the kind of sample changes**, the active engine is the first
  that applies of:

  | # | Rule | Example for a crystal |
  |---|---|---|
  | 1 | The preferred engine, if it was found | CASTEP preferred and found: CASTEP |
  | 2 | The first found engine that can run the sample, in card order | No preference, both found: Quantum ESPRESSO. Only CASTEP found: CASTEP. CASTEP preferred but gone: Quantum ESPRESSO, and the preference stays saved |
  | 3 | The preferred engine, although not found | Neither found, CASTEP preferred: CASTEP, so its path can be configured |
  | 4 | The first engine that can run the sample | Neither found, no preference: Quantum ESPRESSO |

- **A click on a card** calls the new slot `setEngine(name)`. It makes that engine active
  and saves it as the preference, found or not: a card that is not found must be
  selectable, or its path could not be set. It is refused for an engine that cannot run
  the sample. The cards are not clickable while a job runs; a switch would be harmless
  anyway, as the job keeps its own adapter (below).
- `redetect` and `setEnginePath` do not change the active engine.
- `setEngine` emits the same signals as the switch in `set_sample`, plus
  `kpointsChanged`, since each engine has its own k-point settings.
- [EngineCard.qml](../src/EasyQM/Gui/Components/EngineCard.qml) becomes clickable when it
  has no `problem`. The active card keeps the blue border; a usable inactive card is no
  longer faded.
- Each engine already keeps its own `Method`, so switching back loses nothing.
- `Job` already keeps the adapter of the job that ran last (`_job_adapter`), and
  `_relay_results` reads with it. Results therefore stay with the engine that produced
  them after a click on another card.

### 4.2 Environment of the engine process

- New `EngineAdapter.environment(settings) -> dict[str, str]`, empty by default. It gets
  the run settings, because the thread count comes from there.
- The values are applied on top of the application's environment, which is otherwise
  inherited unchanged. A `PATH` value is put in front of the inherited one, with the
  platform's separator.
- `JobRunner.start` takes the merged environment once per job and uses it for every
  step. Detection (`banner`) uses `environment(RunSettings())`.
- CASTEP sets `OMP_NUM_THREADS` and `OPENBLAS_NUM_THREADS` to the cores setting. Without
  them an OpenMP build takes every core while the page says one. The Cores control is
  fixed at 1 today, so both are 1.
- `PSPOT_DIR` is not set for the process: potential files are copied into the run folder
  (section 5.2).

### 4.3 Steps with their own log file

Today the runner gets a list of commands and one output file that receives their standard
output. The GUI follows that file.

- A command becomes a step:

  ```python
  @dataclass(frozen=True)
  class Step:
      command: list[str]
      title: str = ''    # 'Band structure'; with a log, written as a header line before it
      log: str = ''      # file the program writes its log to; '' means standard output
      errors: str = ''   # glob of files to append after the step, 'job-bands.*.err'
  ```

- `EngineAdapter.steps(executable, input_names)` returns the steps. Its default wraps
  the existing `commands()`, so the other two adapters do not change. A step without a
  `log` runs exactly as today: its standard output goes straight into `job.out`.
- CASTEP returns **one step per seed**, with the bare seed as the argument (`castep job`,
  `castep job-dos`). `input_files` returns two files per seed, so `steps()` works from the
  seeds, not from the file names.
- For a step with a `log`, the runner is the only writer of `job.out`:
  1. It appends the header `==> job-bands: Band structure`.
  2. It starts the program with standard output and error sent to `job-bands.stdout`.
  3. On every poll it appends what the program added to the log since the last poll. It
     keeps a byte offset per step, so nothing is read twice, and a log file that does not
     exist yet counts as empty.
  4. When the program has ended, it appends the rest of the log, then `job-bands.stdout`
     if it is not empty (a Fortran runtime error lands there), then the `errors` files in
     name order.
  5. Only then does it judge the step (section 4.4) and start the next one.
- `job.out` stays the one file the GUI follows, the Summary page shows and the parser
  reads. The header lines give the adapter step markers that do not depend on the
  wording of a CASTEP version.
- `poll` and `finish` can be called again after the end without appending anything
  twice. `stop` ends the program; `finish` then appends what the log holds.

### 4.4 A failed step ends the job as failed

Today the runner starts the next program when the current one exits with code 0, and
`Job._finish` reports **Completed** when the last exit code is 0 and
`adapter.succeeded(whole output)` is true. With CASTEP every exit code is 0, and a
`Total time` line of an earlier step would satisfy a whole-output check.

- New `EngineAdapter.step_succeeded(text) -> bool`, true by default. The runner calls it
  with the text of the step that just ended, after the last of its log was appended.
- The next step starts only if the exit code is 0 and `step_succeeded` is true.
  Otherwise the workflow ends and `poll()` returns `STEP_FAILED` (−2) when the exit code
  was 0, or the exit code itself. −1 stays "could not be started".
- `Job._finish` therefore reports a failed job without any change to its condition.
  Stop takes precedence, as today.
- The step strip needs no index from the runner. The header of the failed step is the
  last one in the output, so `current_step` already points at it, and that step takes the
  job's failed state. The steps before it stay completed and their results are read.
- New `EngineAdapter.failure_reason(output) -> str`, empty by default, called with the
  output of the failed job. CASTEP reads only the part after the last header, the failed
  step's. `Job._finish` uses it for the message: `CASTEP failed in Density of states
  after 18 s: electronic_minimisation of current_cell failed`, not `ended with exit code
  0`. Without a reason the message is the present one.
- CASTEP's `succeeded(output)` is also strict: the output has at least one header, and
  every header is followed by a `Total time` line before the next header.

### 4.5 Results from the run folder

- New `EngineAdapter.read_results(folder, output)`. Its default returns
  `self.parse(output)`. `folder` is None when the job never got a run folder.
- [py_backend.py](../src/EasyQM/Backends/Py/py_backend.py) `_relay_results` calls it with
  the job's folder in place of `parse`.
- It is called for failed and stopped jobs too. A file that is missing, incomplete or
  unreadable leaves out the result it would give and nothing else.

### 4.6 Engine-specific options

The Method page's **Extra controls** tab already has an empty group, `Engine-specific
(ORCA)`. It becomes the place for every option that only the active engine has, filled
from the adapter, so no option of one engine is named in shared code or QML.

- New `EngineOption(name, label, choices, default, tooltip='')` in `base.py`, and
  `EngineAdapter.engine_options(elements) -> tuple[EngineOption, ...]`, empty by
  default. It takes the elements of the sample, because a list can depend on them (the
  potential folders that cover every element, section 5.2).
- `Method` (logic) gets `engine_options: dict[str, str]`, keyed by option name. A
  missing key means the option's default, so an adapter never needs a key to be there.
- The `Method` part keeps the active adapter's options for the current sample. It asks
  again when the sample or the engine changes and on reset. A value that is no longer
  among the choices goes back to the default, and the `warning` signal of section 4.7
  says so.
- One property and one slot serve every option: `engineOptions` (`[{name, label,
  choices, value, tooltip}]`) and `setEngineOption(name, value)`, with the signal
  `engineOptionsChanged`.
- The group's title follows the active engine, `Engine-specific (CASTEP)`. It shows one
  labelled combo box per option, and `No engine-specific options` when the list is
  empty, as for ORCA and Quantum ESPRESSO today.
- The options are part of `Method`, so the configuration hash of a job covers them.
- The assistant does not set engine options in this work (section 8, step 4).

### 4.7 Notes and warnings from the adapter

How CASTEP computes frequencies depends on the method (section 5.4). Two adapter hooks
carry this, so the page code does not name an engine or a library:

- `EngineAdapter.frequencies_note(calculations, method) -> str`, empty by default. The
  `Method` part exposes it as `frequenciesNote`; the Frequencies group of the
  Calculations page shows it as one line. It is read again when the selection, an
  option, the method or the engine changes.
- `EngineAdapter.option_warning(name, value, calculations, method) -> str`, empty by
  default. `setEngineOption` calls it after a change made by the user and emits a new
  `warning(str)` signal when it returns text. The Engine-specific group shows it in the
  existing `MessageDialog`. The change itself is kept: it is a warning, not a refusal.
- `PyBackend` gives the `Method` part the calculations logic object, as the job already
  has it.

### 4.8 Smaller items

- **Raman.** [workspace.py:863](../src/EasyQM/Backends/Py/workspace.py#L863) tests the
  engine name to refuse Raman. This becomes an adapter attribute (`raman = False` for
  both crystal engines). The Raman checkbox stays as it is: both crystal adapters refuse
  it when they write the input, so Run reports it. Greying the checkbox is not part of
  this work.
- **Detection of a program that does not start.**
  - `banner()` in [base.py](../src/EasyQM/Backends/Py/logic/engines/base.py) discards the
    exit code. A companion `probe(command, environment)` returns the text and the code.
  - `_card_text` drops `detail` when `found` is false. It shows `detail` when there is
    one, and the present text otherwise.
  - The file-dialog filter builds `Path(program).stem + '.exe'`, which turns
    `castep.serial` into `castep.exe`. `program + '.exe'` is offered as well. The stem
    form stays, because Quantum ESPRESSO's `pw.x` is `pw.exe` on Windows.
- **Provenance.** `configuration()` in [job.py](../src/EasyQM/Backends/Py/job.py) hashes
  the method and settings but not the engine. The adapter's name is added to the method
  hash. The pseudopotential choice is part of `Method` and so already in it.
- **Assistant.** The prompt in `claude_backend.py` says crystals run with Quantum
  ESPRESSO and that no tool chooses the engine. Both sentences change. A `set_engine`
  tool is added next to `set_method`; it is in the group of tools refused while a job
  runs, and its description says the choice is saved for the machine.
- `voice.py` and `speech.py` get CASTEP's capabilities and name in their vocabulary.
- `Engine.CASTEP` already exists in `logic/project.py`.

## 5. The CASTEP adapter

New files `logic/engines/castep.py` and `logic/engines/castep_output.py`, shaped like the
Quantum ESPRESSO pair.

### 5.1 Detection

- Programs looked up: `castep.serial`, `castep.mpi`, `castep`.
- Version from `castep --version`. The card's detail line shows `serial` or `MPI`.
- An MPI build is started as it is, without a launcher, which runs it on one rank. MPI
  runs are later work.
- The runtime DLLs are the installation's business: they are copied next to the
  executable by hand. EasyQM has no setting for them and does not search for them.
- If the file exists but does not start, `EngineInfo.found` stays false, so Run stays
  disabled, and `detail` says why:

  | What happened | Card text |
  |---|---|
  | Exit code `0xC0000135` | `castep.serial.exe does not start (0xC0000135: a DLL it needs was not found)` |
  | Another exit code without a version line | `castep.serial.exe does not start (exit code 0x…)`, as an unsigned 32-bit number on Windows |
  | No answer in 20 s | `castep.serial.exe did not answer` |
  | It ran but printed no `CASTEP version` | found, `Version unknown` |

- Detection also runs `castep --help xc_functional` once and keeps the allowed values.
  If that fails, the curated list is offered whole. Detection runs again after every
  path change, so nothing is cached beyond that.

### 5.2 Choice lists

| Method row | CASTEP choices | Written as |
|---|---|---|
| Method | DFT | – |
| Functional | LDA, PBE (default), PBEsol, RPBE, WC, PW91, BLYP, rSCAN; only those the executable lists | `xc_functional` |
| Dispersion | None, D3, D3(BJ), TS, MBD*, G06 (D2) | `sedc_apply`, `sedc_scheme` (`D3-BJ` for D3(BJ)) |
| Basis set | Plane waves | – |
| *Engine-specific:* Pseudopotentials | Automatic (default); C19, NCP19, QC5, HARD, C19MK2; then folders of potential files | `%block species_pot` |
| *Engine-specific:* Basis precision | coarse, medium, fine (default), precise, extreme | `basis_precision` |
| Reference | Spin-restricted, spin-polarised | `spin_polarized`, always written; with spin `spin` = multiplicity − 1 and `spin_fix : -1` |
| Occupations | Smearing (metals), fixed (insulators) | `fix_occupancy` |
| SCF convergence | Loose 1e-5, normal 1e-6, tight 1e-8, very tight 1e-10 eV/atom | `elec_energy_tol` |
| SCF iterations | number, at least 3 | `max_scf_cycles` |
| K-points | the grid the page shows | `kpoint_mp_grid` |
| Auxiliary basis, solvation, grid, stability check | none; rows hidden | – |

Notes:

- **Functionals.** The list is curated, not the raw `--help` output. The raw list has 32
  entries, among them `ZERO`, `LDA-X` and `SHF-LDA`, which would confuse more than help.
- **Hybrids** (HSE06, PBE0, B3LYP) are left for later. They need norm-conserving
  potentials, cost far more, and rule out analytical phonons. The same decision was taken
  for Quantum ESPRESSO in OTHER_FUNCTIONALS.md.
- **Dispersion.** CASTEP does not support every scheme with every functional. The adapter
  does not duplicate that table; CASTEP's own error reaches the user through
  `failure_reason`. The one case the adapter does know is frequencies (section 5.4).
- **Spin.** `spin_polarized : false` is written for a spin-restricted run, because
  CASTEP otherwise polarises a cell with an odd number of electrons on its own.
  `spin_fix : -1` holds the spin under smearing, so that a multiplicity means the same as
  Quantum ESPRESSO's `tot_magnetization`. One net spin cannot describe an
  antiferromagnet; site moments are outside this work.
- **Charge** is written as `charge`. Memory is not used (`uses_memory = False`).
- **Limits CASTEP checks when it reads the input.** `input_files` raises a clear message
  before anything starts: `CASTEP needs at least 3 SCF iterations` and `CASTEP needs at
  least 2 optimisation steps`. A run that merely hits a limit is a different thing
  (section 5.5).

**Pseudopotential libraries**

- `Automatic` resolves to `C19` or `NCP19` (section 5.4). `C19` is EasyQM's choice;
  CASTEP's own default since version 25 is `C19MK2`.
- A built-in library is written as one word in `%block species_pot`.
- **Folders of files.** `PSPOT_DIR` is a search path: CASTEP looks in the folders it
  lists and in the run folder, by bare file name. EasyQM offers each folder named in the
  application's `PSPOT_DIR`, and each folder directly inside one of those, that has
  potential files (`.usp`, `.uspcc`, `.recpot`, `.upf`).
  - A file belongs to an element when its name is the symbol followed by `_`, `-`, `.`
    or nothing before the extension, without regard to case. `C_…` does not match Ca
    or Cl.
  - A folder is offered only if it has exactly one file for every element of the sample.
    A folder with none or with two for some element is left out.
  - The chosen files are copied into the run folder and written as one `element file`
    line per species. The run folder is then complete in itself, paths with spaces do
    not matter, and the project keeps the potentials it used.
  - The value kept in `Method` is the folder's path; the row shows its name.
  - Potential files are made for one functional and are ultrasoft or norm-conserving,
    and neither can be read from a `.usp` name. The row's tooltip says the functional is
    not checked. For frequencies such a folder counts as unknown (section 5.4).
- On this machine the list shows `Automatic` and the five built-in libraries, as no such
  folder exists.

### 5.3 Workflow

One CASTEP run does one task. A workflow is one ground-state run and up to three runs
that continue from its checkpoint, all in one folder. A single function `runs(sample,
calculations, method)` returns them; `input_files`, `steps` and the step markers all use
it.

| Seed | When | `.param` | `.cell` beyond the structure |
|---|---|---|---|
| `job` | always | `task : geometryoptimization` if Optimisation is ticked, else `task : singlepoint` | see below |
| `job-phonon` | Frequencies | `task : phonon` or `phonon+efield` (section 5.4), `continuation : job.check` | `%block phonon_kpoint_list` with Γ |
| `job-bands` | Band structure | `task : spectral`, `spectral_task : bandstructure`, `spectral_nextra_bands`, `continuation : job.check`, `write_checkpoint : none` | `%block spectral_kpoint_list` |
| `job-dos` | Density of states | `task : spectral`, `spectral_task : dos`, `spectral_nextra_bands`, `continuation : job.check`, `write_checkpoint : none` | `spectral_kpoint_mp_grid` = SCF grid × factor |

- **`job` always runs.** With only Frequencies, Band structure or Density of states
  ticked it is a single point that nothing on the page asked for by name, as `job.in` is
  for pw.x. Every checkpoint a child reads therefore has a run that wrote it. All 31
  selections of the five crystal calculations give `job` plus one child per ticked
  child.
- **Every run has the whole method**: functional, dispersion, basis, library,
  occupations, spin, charge, SCF settings and k-point grid are written in each `.param`
  and `.cell`, so no run depends on which settings a checkpoint restores.
- **Step strip.** The markers are the header lines of section 4.3 and two lines of the
  `job` log.

  | Step | Shown as started when the output has |
  |---|---|
  | First ticked calculation | nothing needed; it also covers a `job` single point nothing asked for |
  | Optimisation, after a single point at the input geometry | `LBFGS: finished iteration 0` |
  | Single point at the optimised geometry | `LBFGS: Final Configuration` |
  | Frequencies, Band structure, Density of states | `==> job-phonon:`, `==> job-bands:`, `==> job-dos:` |

- **Single point with an optimisation.** As with Quantum ESPRESSO, the energy at the
  input geometry is the optimiser's iteration 0 and the energy at the optimised geometry
  its last. No extra run.
- **Structure.** Written as `lattice_cart` and `positions_frac`, in the sample's atom
  order. `lattice_abc` is never used, so CASTEP keeps the sample's orientation and
  Cartesian positions can be compared.
- **Fixed atoms.** `%block ionic_constraints` in `job.cell`, three lines per fixed atom.
  The atom is addressed as CASTEP does: its species and its number among the atoms of
  that species, counted in sample order. The children write no constraints; the
  checkpoint carries them, and a phonon run still computes all 3N modes.
- **Cell.** `fix_all_cell true` for "Positions only".
- **Optimiser.** `geom_method : LBFGS` is written, so that the lines the reader looks for
  do not depend on a default. `geom_max_iter` is the step limit.
- **Optimisation thresholds.** "Normal" is CASTEP's default set (2e-5 eV/atom,
  0.05 eV/Å, 1e-3 Å, 0.1 GPa). Loose, tight and very tight scale from it; the exact
  values are settled with the tests.
- **Nothing to optimise.** If every atom is fixed and the cell is not optimised,
  `input_files` raises `Nothing to optimise: every atom is fixed.` The case CASTEP finds
  itself, a structure held by symmetry, is handled when reading (section 5.6).
- **Symmetry.** `symmetry_generate` is written unless an atom is fixed, as the Quantum
  ESPRESSO adapter writes `nosym` then. With symmetry the optimisation keeps the
  symmetry of the input structure; that is the same for both engines.
- **Empty bands.** With fixed occupations `job` gets `nextra_bands : 4`, so that the SCF
  levels show the gap.
- **Band path.** The k-points come from `logic.kpath`, written as an explicit list with
  equal weights. CASTEP keeps every point, in order, also symmetry-equivalent ones and a
  repeated Γ. `kpath.path_kpoints` gets a companion that returns every point. Each named
  point carries its name as a comment on its line (`0.5 0.0 0.5 0.01 ! X`), for a reader
  of the file. The parser names the points from the path of the cell in `job.cell`, the
  one the list was made for, as the pw.x parser does with the first cell it prints.
- **Disk.** The children's checkpoints are never read, hence `write_checkpoint : none`
  for bands and DOS.

### 5.4 How frequencies are computed

One function decides, from the whole method:

```python
def phonon_plan(method, options, library) -> PhononPlan   # .dfpt, .ir, .library, .reason
```

**Analytical (DFPT, `task : phonon+efield`, with IR intensities)** is used only if all of
these hold. Otherwise the run is `task : phonon` with `phonon_method :
finitedisplacement`, and the result has frequencies without IR intensities.

| Condition | Why | Reason shown when it fails |
|---|---|---|
| The type is "Analytical (if available)" | the user's choice | – |
| The library is `NCP19` | DFPT needs norm-conserving potentials; `USP + PHONON+EFIELD` is an error | `C19 is not norm-conserving` |
| Occupations are fixed | the electric-field response needs an insulator; with smearing CASTEP runs DFPT anyway, and for a metal the numbers differ from finite displacement | `smearing is on` |
| Dispersion is None, TS or G06 | the other schemes have no second derivatives; the run aborts | `D3 has no analytical second derivatives in CASTEP` |
| The functional is not rSCAN | it runs and gives wrong frequencies | `rSCAN has no analytical second derivatives in CASTEP` |
| The reference is spin-restricted | not checked on this build | `spin-polarised` |

- A folder of potential files counts as not norm-conserving, because its type is not
  known. Finite displacement works with either type.
- **The `Automatic` library** is `NCP19` when Frequencies is ticked and every other
  condition of the table holds, and `C19` otherwise. So `NCP19`, which needs a higher
  cut-off and changes the optimised geometry, is used only when it buys IR intensities.
  The whole workflow of that job runs with the resolved library, since the phonon run
  continues from the first run's checkpoint. Nothing is switched in the Method page and
  nothing has to be put back: the row keeps showing `Automatic`.
- **A library chosen by the user is never replaced.**
- **Where the user sees it:**
  - `frequencies_note`, one line, always present for CASTEP:
    `Analytical (DFPT) with IR intensities; pseudopotentials NCP19.` or `Finite
    displacement, no IR intensities: smearing is on.`
  - `option_warning` when the user picks a library and Frequencies is ticked with the
    Analytical type: `With C19 the frequencies are computed by finite displacement and
    have no IR intensities. NCP19 or Automatic gives both.` The last sentence is left
    out when another condition of the table fails too, since it would not be true.
- **Raman** is refused when the input is written, as for Quantum ESPRESSO.
- **The geometry must be relaxed.** CASTEP refuses a phonon run when the largest force
  exceeds `geom_force_tol`. `job-phonon.param` carries the same `geom_force_tol` as the
  optimisation of that job, or CASTEP's default without one. The limit is never raised
  to get a run through. The failure reason is rewritten for the user: `Frequencies need
  an optimised geometry: the largest force is 0.12 eV/Å. Tick Optimisation.`
- **Thermochemistry.** Temperature and pressure are not written; a crystal's Γ modes
  give no thermochemistry here, as for Quantum ESPRESSO.

### 5.5 Success and failure

| What happened | Step | Job | What follows |
|---|---|---|---|
| The log has `Total time` | succeeded | goes on | next step |
| No `Total time` (SCF failed, input rejected, phonon refused, program crashed) | failed | **Failed**, reason shown | nothing more starts |
| `.err` text after a completed step | succeeded | goes on | the text is in the log and otherwise ignored |
| Optimisation used all its steps | succeeded; `Optimisation` marked not converged | goes on | children run at the last geometry; a phonon child is then judged by CASTEP's own force check |
| Nothing to optimise | succeeded; converged with no cycles | goes on | children run at the input geometry |
| A child failed after a good `job` | failed | **Failed**, with that child named | results of the completed steps are shown |
| Stop | – | **Stopped** | results of the completed steps are shown |
| A program cannot be started | – | **Failed**, exit code −1 | as today |

- `step_succeeded` is "the step's log has a `Total time` line".
- No `failure_marker`: a failed step ends the job at once, and the strip marks it then.
- `failure_reason` is, in this order: the rewritten force message of section 5.4; the
  first line of the failed step's own `.err` text, without the `ERROR:` prefix and the
  trace stack; the last non-empty line of its standard-output capture. The `.err` file of
  an earlier, completed step is never used, because only the failed step's text is
  passed in.
- The sample is moved to the optimised geometry only when the job completed and the
  optimisation converged, as today.

### 5.6 Reading the results

`castep_output.py`, energies converted to Eh and levels to eV like the other parsers.
`read_results(folder, output)` splits the output at the header lines and reads each
part, then the files beside it.

| Result | Source |
|---|---|
| Final energy | see "Energies" below |
| Optimisation: energies, criteria, converged | `LBFGS: finished iteration N with enthalpy=`, the criteria table (dE/ion, \|F\|max, \|dR\|max, Smax), `LBFGS: Geometry optimization completed successfully` |
| Initial and final atoms, final cell | `job.cell` and the first and last frame of `job.geom`; see "Atoms" below |
| Frequencies and IR intensities | the first `Vibrational Frequencies` table of `job-phonon` |
| Band structure | `job-bands.bands` for the levels, the path of `job.cell` for names and branches |
| Density of states | `job-dos.bands`: levels, weights, Fermi energy |
| Band edges and gap | `results.band_edges` over the levels of the three `.bands` files |

**Energies.** One definition per case, written down in `castep_output.py`:

| Run | `final_energy` |
|---|---|
| Fixed occupations | the last `Final energy =` |
| Smearing | the last `Final free energy (E-TS) =`; this is what the forces belong to and what pw.x's `!` energy is |
| With dispersion | the `Dispersion corrected` form of the same line |
| Optimisation | `LBFGS: Final Enthalpy`, which is also the last point of the trace |

- The trace has one point per accepted iteration, from the `finished iteration` lines.
  The other `Final energy` lines of an optimisation (trial steps, the three cut-offs of
  the finite-basis correction) are not read.
- The single point at the input geometry is iteration 0 of the trace.
- At zero pressure the enthalpy is the energy plus the finite-basis correction, so trace
  and final energy agree.

**Optimisation states**

| Log | `Optimisation` |
|---|---|
| `completed successfully` | converged |
| `failed to converge after N steps` | not converged; trace and last geometry kept |
| `nothing to optimise - skipping relaxation` | converged, no cycles, final geometry = input |
| None of these (the run failed) | not converged; the trace so far |

`Results.optimisation.criteria` is filled for the first time for a crystal; the Summary
card already shows it for ORCA.

**Atoms.** CASTEP reports atoms by species, not in the sample's order.

- The element sequence of the sample is read back from `job.cell`, which the adapter
  wrote in sample order. CASTEP's atom "species X, number n" is the n-th atom of
  element X in that sequence. This does not depend on the order in which CASTEP lists
  the species.
- `initial` is the geometry of `job.cell`. `final` is the last frame of `job.geom`,
  converted from bohr with that frame's own cell. If CASTEP moved an atom by a lattice
  vector relative to `job.cell`, the same vector is taken off the final position, so the
  atom does not jump cells.
- Without a `job.geom` (nothing to optimise, or a failure before iteration 0) `final`
  is `initial`.
- `Sample.apply_optimisation` then finds `initial` at the sample's positions, in order,
  for an interleaved structure as for any other.
- `parse(output)`, without a folder, reads what the log alone holds: the energies, the
  optimisation trace and the frequencies, with no geometry. No `Optimisation` geometry
  means nothing is applied to the sample.

**Frequencies**

- CASTEP applies the acoustic sum rule at Γ itself, so the three modes nearest zero are
  the acoustic ones, as the Quantum ESPRESSO parser takes them after dynmat.x.
- IR intensities are read only if the log of `job-phonon` says `Phonon followed by
  E-field`. In every other run `ir_intensity` is `None`: the column is printed anyway,
  with zeros, blanks or noise, and the `Y`/`N` flags are symmetry labels, not
  intensities.
- (D/Å)²/amu × 42.2561 gives km/mol. NaCl's 2.2114 is the test value.
- Both table layouts are read: with `irrep.` and `active` columns, and without.
- For a polar crystal the first table holds the TO modes, which is what an IR spectrum
  shows. The second table (`q->0 along …`, with `LO` modes) is not read.

**Bands and DOS**

- The `.bands` header has one or two spin components: one or two electron counts, one or
  two eigenvalue counts, `Fermi energy` or `Fermi energies`.
- A file is used only if it is whole: the stated number of k-points, each with the
  stated number of levels per spin, all finite. A file cut short leaves out that result
  and no other.
- K-points are sorted by their index. Distances along the path come from the cell in the
  file, in Å⁻¹. Names, ticks and branch starts come from one helper in `logic/kpath.py`
  that the pw.x parser shares: two named points in a row are a jump.
- `.bands` weights sum to 1. `DensityOfStates.weights` follows pw.x and sums to 2
  without spin, so they are doubled for one spin component and left alone for two.
- **Filled levels.** For an insulator the electron counts of the header give the filled
  bands: half the count without spin, the count of each channel with spin.
- **Fermi energy.** `Results.fermi_energy` is set only if the `job` log says `Treating
  system as metallic` and, with spin, the two values agree within 1e-4 Ha. The Summary
  uses it to label a metal, and CASTEP prints a Fermi energy for an insulator too. With
  the spin held, the two channels have different Fermi levels and none is set; the edges
  then come from the electron counts.
- The three `.bands` files of a job share one geometry and one ground state, so their
  levels can be combined for the band edges.

## 6. Files touched

| File | Change |
|---|---|
| `logic/engines/castep.py`, `castep_output.py` | new |
| `logic/engines/base.py` | `EngineOption`, `engine_options`, `environment`, `steps`, `step_succeeded`, `failure_reason`, `read_results`, `frequencies_note`, `option_warning`, `raman`; `probe` beside `banner` |
| `logic/runner.py` | `Step`, environment, header and log copying, standard-output capture, check between steps, `STEP_FAILED` |
| `logic/method.py` | `Method.engine_options` |
| `logic/kpath.py` | every point of a path as a list; the distances, ticks and branches of a list of k-points, shared with the pw.x parser |
| `logic/results.py` | the band edges over several sets of levels, moved from the pw.x parser |
| `method.py` (backend part) | CASTEP adapter, `setEngine`, preferred engine, `set_sample`, engine options, `frequenciesNote`, `warning` signal, `_card_text`, file filter |
| `job.py`, `py_backend.py` | steps, environment, failure message, engine in `configuration`, `read_results`, elements and calculations relayed to `Method` |
| `workspace.py`, `logic/claude_backend.py`, `voice.py`, `logic/speech.py` | `raman` attribute, prompt text, vocabulary; later the `set_engine` tool |
| `EngineCard.qml`, `MethodView.qml`, `Extra/Layout.qml`, `Extra/Groups/EngineSpecific.qml`, `VibrationalFrequencies.qml`, `BackendWrapper.qml` | clickable cards, Engine-specific group, note line |
| `tests/` | see section 7 |
| `GENERAL_DESIGN.md`, `PLANNED_FEATURES.md`, `README.md` | CASTEP listed as supported |

## 7. Tests

**Shared code**, with the existing fake adapters and fake processes:

- Engine choice: the four rules of section 4.1; a click on a card that was not found; a
  stored name that matches nothing; `setEngine` refused while a job runs; molecule →
  crystal → molecule.
- Environment reaching the process; `PATH` put in front; inherited variables kept.
- Runner: a step with a log file being followed; a log that appears late; a final line
  written just before exit; the header, log, standard output and `.err` text each once
  and in that order; `poll` and `finish` called twice.
- A chain that stops when `step_succeeded` is false: `STEP_FAILED`, no later launch, the
  failed step marked in the strip, the earlier ones completed.
- Stop between two steps; a second step that cannot be started.
- `read_results` default; the `warning` signal; the note line.
- The file filter for `castep.serial` (`castep.serial.exe`), `pw.x` (`pw.exe`) and
  `orca`; the card text of a program
  that does not start.
- ORCA and Quantum ESPRESSO pass their tests unchanged.

**CASTEP input**

- The runs of all 31 selections of the five calculations, and of none: `job` first, one
  child per ticked child, every child with `continuation : job.check`.
- `.cell` and `.param` text per row of section 5.3, as `test_logic_quantum_espresso.py`
  does for pw.x.
- `phonon_plan` for every row of the table in section 5.4, and `Automatic` resolving to
  `NCP19` only when all of them hold.
- The warning text with and without its last sentence.
- Interleaved NaCl with the second Na fixed: the constraint names `Na 2`.
- Spin-restricted and spin-polarised `.param`; charge.
- Refusals: Raman, fewer than 3 SCF iterations, fewer than 2 steps, every atom fixed.
- Potential folders: `C` against `Ca` and `Cl`; two files for one element; a folder that
  loses an element when the sample changes.

**CASTEP output**, from the runs of section 2, trimmed, as fixtures in `tests/`:

- Single point with fixed occupations and with smearing; with dispersion.
- Optimisation: converged, stopped at its limit, nothing to optimise, SCF failed with its
  `.err` file; variable cell, with trace and final energy agreeing.
- Interleaved NaCl: atoms back in sample order, the geometry applied to the sample.
- Phonons: Si by DFPT, NaCl with both Γ tables and its IR value, finite displacement
  with a filled IR column giving `None`, the layout without symmetry, the completed run
  that also has an `.err` file, the run refused for its forces.
- `.bands`: one and two spin components, a repeated Γ, a file cut short, an insulator's
  Fermi line not marking a metal.
- `succeeded` on an output whose second step has no `Total time`.

**Detection**: version text, the missing-DLL case, a time-out, the `--help` list and its
failure, all with `subprocess.run` patched as in the existing tests.

**By hand, on this machine**, after the DLLs are copied next to the executable:

- The silicon workflow through the application, once with `Automatic` and smearing and
  once with `Automatic` and fixed occupations.
- Band structure alone; Density of states alone.
- PBE + D3 with Analytical frequencies: finite displacement, no IR.
- A DOS child made to fail after a good `job`: the job ends **Failed** with that step
  named.
- The single-point → DOS recipe of the GPT review, which failed there once.

## 8. Order of work

1. **Shared changes** (section 4). Each is testable without CASTEP. Quantum ESPRESSO and
   ORCA must pass their tests unchanged.
2. **Adapter, single point and optimisation**: detection, choice lists, `job` seed,
   parser for energies and geometry, atom order.
3. **Frequencies, bands, DOS**: `phonon_plan`, the continuation runs, the `.bands`
   reader.
4. **Assistant, voice, documents.** The `set_engine` tool and setting engine options
   through the chat come here; steps 1 to 3 only correct what the assistant is told.

The first thing to run through the application is the two-seed chain (single point, then
DOS), the D3 frequencies case and a child that fails with exit code 0. Those three show
that the right calculation runs, that its result is recognised and that the user is told
which step failed.

Later, not part of this work:

- Hybrid functionals; Raman; MPI runs; threads above one.
- Analytical frequencies with smearing, rSCAN or spin, once each is validated.
- LO modes of polar crystals; IR from finite displacement, which CASTEP can also do.
- Phonon dispersion and `.phonon` / `.castep_bin` export for Euphonic and AbINS, which
  PLANNED_FEATURES.md names as the reason CASTEP comes first.

## 9. Decisions

Decided by the project owner, 2026-11-26:

1. **Runtime DLLs.** Copied by hand into the executable's folder. EasyQM only reports an
   executable that does not start (section 5.1).
2. **Pseudopotential library.** `C19` by default, `NCP19` for frequencies, with a warning
   when the user picks a library that is not norm-conserving.
3. **Default crystal engine.** Quantum ESPRESSO, until the user clicks the CASTEP card.

Changed by this revision, confirmed by the owner on 2026-11-27:

- **Decision 2 is carried out by an `Automatic` entry**, not by changing the value on the
  page and putting it back later. The behaviour asked for is kept. What goes is the
  stored "library that was replaced", which both reviews found undefined across reset,
  engine changes and edits made while Frequencies stays ticked.
- **Decision 2 is narrowed**: `NCP19` is used only when the rest of the method allows
  analytical frequencies. With smearing or D3 it would cost time and change the geometry
  for no IR intensities.
- **Decision 3 applies when both engines are found.** With only CASTEP installed, CASTEP
  is active (section 4.1).

Taken as recommended, with no objection raised:

4. **ASE.** Not used (section 3).
5. **Where the engine preference lives.** Machine settings, like the executables. The
   project file records which engine a job used but does not restore the Method page.
6. **`PSPOT_DIR` folders.** In the first version, with the files copied into the run
   folder.

Settled by this revision:

7. **Analytical frequencies need fixed occupations**, although this build runs DFPT with
   smearing. For a metal the result differed from finite displacement.
8. **An optimisation that did not converge does not stop the chain.** Bands and DOS run
   at the last geometry, as with Quantum ESPRESSO; the Optimisation step is marked not
   converged and the sample is not moved.
9. **The engine cards are not clickable while a job runs.**
10. **`job.out` has one writer** for steps with a log file; CASTEP's standard output is
    captured separately and appended.
11. **Engine-specific options go in Extra controls** (owner, 2026-11-27): every option
    only one engine has is in the `Engine-specific (<engine>)` group, not in the Basic
    controls. For CASTEP these are the pseudopotential library and the basis precision.

## 10. Accepted limits

These are known and not solved in this work. Each is the same for Quantum ESPRESSO
today, or is a matter for all engines.

- **Child inputs are written before `job` runs.** The band path and the DOS grid come
  from the input cell. The k-points are fractional, so they stay right when the cell
  relaxes; only an optimisation that changes the lattice type would make the path the
  wrong one for the final cell. The names shown are then still those of the path that
  was computed, because they come from the cell in `job.cell`.
- **Symmetry is kept during an optimisation**, so a displacement that would lower it is
  not found.
- **A second Run that fails while it is being prepared** leaves the previous job's
  output and results on the page under a failed state. `read_results` reads the same
  previous folder, so it does not make this worse. To be fixed for all engines.
- **`apply_optimisation` compares positions only**, not the cell or the charge. A cell
  edited during a run with the atoms left in place is not noticed. All engines.
- **The gap is the gap of the sampled k-points.** `band_edges` is shared code.
- **Memory** is editable although CASTEP ignores it; the assistant already refuses it
  through `uses_memory`.
- **One net spin** for the cell; no site moments.

## 11. What the reviews changed

Both reviews were checked against the code at `ea23035` and, where they disagreed,
against the executable.

**Taken, from both**

| Finding | Where |
|---|---|
| Every workflow needs a first run; one command per seed | 5.3 |
| A failed child after a good parent would show as Completed | 4.4, 5.5 |
| D3 + NCP19 + fixed occupations aborts; the method must be judged as a whole | 5.4 |
| CASTEP orders atoms by species; constraints and the applied geometry break | 5.3, 5.6 |
| The optimisation reader: nothing to optimise, trial energies, energy line under smearing | 5.6 |
| Spin relaxes under smearing; the spin `.bands` header | 5.2, 5.6 |
| `environment()` cannot see the run settings | 4.2 |
| File filter, `banner` exit code, card detail | 4.8, 5.1 |
| Iteration limits against convergence windows | 5.2 |
| `PSPOT_DIR` is a search path; element prefixes; copying the files | 5.2 |
| The choices need the elements; the value must be checked again | 4.6 |
| The engine rule against decision 3; a preferred engine that is gone | 4.1, 9 |
| Engine missing from the configuration hash | 4.8 |
| A Fermi line on an insulator must not mark a metal | 5.6 |
| Unavailable IR is `None`; first Γ table is TO | 5.6 |
| One writer for `job.out` | 4.3 |
| The restore of a replaced library is undefined | 5.4, 9 |

**Not taken, or taken differently**

| Finding | Outcome |
|---|---|
| GPT blocker: DOS continuation fails with `corrupted GENERAL block` | Not reproduced by the CC review, nor on a second machine for this revision. The chain stays. The recipe is a hand test (section 7), and such a failure would now end the job as failed with CASTEP's message |
| GPT: write child inputs at step boundaries, or run children independently | Not done. Section 10; the names are made independent of the final cell instead |
| GPT: the capped run prints no final `Cell Contents` | Not reproduced. Geometry is read from `job.geom` in any case |
| GPT: finite displacement prints numeric zeros; CC: only Y/N flags | Both seen, and blanks and noise as well. The reader goes by the task, not by the column |
| GPT: do not drop the three lowest modes; identify translations from eigenvectors | Not done. CASTEP applies the sum rule itself; same rule as the pw.x reader |
| GPT: expose LO modes | Later (section 8) |
| GPT: rSCAN DFPT ran, worth advertising after a check | Checked: 649 against 534 cm⁻¹. Excluded |
| CC: write atoms grouped by species and keep the permutation | Sample order is written and the order read back from `job.cell`; no permutation to keep, and no reliance on how CASTEP orders species (it is by atomic number, not by first appearance) |
| CC: runner keeps the failed step's index | Not needed: the failed step's header is the last in the output |
| GPT: stop dependent work after an optimisation that did not converge | Not done, decision 8. CASTEP's own force check covers frequencies |
| GPT: cache `--help` by executable identity | Not done. 0.1 s, and detection runs after every path change |
| GPT: grey out Raman, temperature and pressure; apply-guard on cell and charge; qualified gaps; stale results after a failed preparation | True for every engine; section 10, not CASTEP work |
| GPT: full UI matrix of acceptance tests | The planner, runner and reader cases are in section 7; the rest waits |

**Found while checking, in neither review**

- CASTEP refuses a phonon run on a geometry with forces above `geom_force_tol`
  (section 5.4).
- DFPT is not refused with smearing, and `phonon+efield` runs with it too (decision 7).
- A cell with an odd number of electrons is spin-polarised unless told otherwise
  (section 5.2).
- A continuation carries the ionic constraints from the checkpoint (section 5.3).
- The frequency table has a second layout, without symmetry columns (section 5.6).

## 12. Related work elsewhere

The per-functional pseudopotential libraries for Quantum ESPRESSO that
OTHER_FUNCTIONALS.md describes are a separate project on another machine and are not on
this branch. They are outside this design. When they arrive, the Pseudopotentials row of
section 4.6 is where those libraries would show.
