# Review of the CASTEP design

Reviewed 2026-11-26 against [ADD_CASTEP_DESIGN.md](ADD_CASTEP_DESIGN.md), EasyQM at
`926ebc5`, and `D:\CASTEP\mingw_x86_64_gfortran10--serial\castep.serial.exe` (26.11,
build `b7f537205`). I also checked the claims of
[ADD_CASTEP_REVIEW_GPT.md](ADD_CASTEP_REVIEW_GPT.md) against the code and the executable
(section 4).

## 1. Verdict

The architecture is right. ASE is correctly rejected, the adapter and runner hooks are
small and engine-neutral, and the "first run, then continue from `job.check`" chain works
on this build. That includes a chain that follows a variable-cell optimisation (section 2).

The design is **not complete enough to implement as written**. Six gaps would give wrong
results or broken runs in common cases:

| # | Gap | What the user would see |
|---|---|---|
| A | No first run when only Frequencies, Band structure or DOS is ticked | The children continue from a `job.check` that nothing wrote |
| B | A chain stopped by `step_succeeded` still ends with exit code 0, and CASTEP's `succeeded()` is not defined | A failed DOS run after a good SCF shows as **Completed** |
| C | The DFPT condition leaves out the dispersion | PBE + D3 + NCP19 + fixed occupations aborts (checked) |
| D | CASTEP reorders atoms by species | Fixed atoms pin the wrong atom; the optimised geometry is never applied to an interleaved sample |
| E | The optimisation reader ignores three CASTEP behaviours | A symmetric crystal shows "not converged"; energies are mixed up by about 10–100 meV |
| F | Spin under smearing is not held, and the spin `.bands` header differs | A requested multiplicity silently relaxes away (1 → 0.28 here) |

Each has a small fix, given in section 3. With those fixes, and the smaller items of
section 3.2, I expect the design to work for every combination the Calculations page
offers for a crystal.

## 2. What I ran

All runs used a fresh folder, serial, `OMP_NUM_THREADS=1`, with `C:\msys64\ucrt64\bin` on
`PATH`. The five DLLs are **not** in the executable's folder yet, so on this machine
detection would today report "does not start" (decision 1 has not been carried out).

| Probe | Result |
|---|---|
| GPT's recipe: Si, C19, fixed occupations, `nextra_bands 4`, single point, then DOS with `continuation : test.check` | **Both completed.** The child logged `Reading continuation data from model file test.check` and wrote a valid `follow.bands`. No `.err` file. |
| Si, NCP19, medium basis, variable-cell optimisation (30 steps), then DOS and bands continuations | **All three completed.** Both children's `.bands` hold the optimised (distorted) lattice. The optimisation itself hit its 30-step limit but still ended with `Total time`. |
| Same with a coarse basis | The SCF failed inside the optimisation: no `Total time`, `job.0001.err`, exit code 0. Each child then tried its own SCF and failed too, which shows the chain must stop. |
| Γ phonons, NCP19, fixed occupations, D3, `phonon+efield` (with and without `phonon_method : dfpt`) | Failed, exit code 0: `Can not currently compute second derivatives with this SEDC scheme … (OBS/JCHS/G06/TS) or … finitedisplacement` |
| Γ phonons, C19, `phonon+efield`, fixed occupations | Failed: `CASTEP does not currently support USP + TASK=PHONON+EFIELD` |
| Γ phonons, C19, smearing, finite displacement | Completed. The table has `ir active` / `raman active` **Y/N flags**, no intensity column. `Acoustic sum rule correction < 0.0267 cm-1 applied`. |
| Si, symmetry, `fix_all_cell`, geometry optimisation | `WARNING - there is nothing to optimise - skipping relaxation`, then `Total time`. No LBFGS lines at all. |
| Si, smearing, `spin_polarized`, `spin : 1`, `charge : 1` | Completed. `Integrated Spin Density = 0.28`, not 1. The `.bands` header reads `Number of electrons 4.000 3.000`, `Number of eigenvalues 8 8`, `Fermi energies (in atomic units) 0.1227 0.1227`. |
| Energy lines | Fixed occupations: `Final energy =`. Smearing: `Final energy, E =`, `Final free energy (E-TS) =`, `NB est. 0K energy (E-0.5TS) =`. Variable-cell runs: three extra SCFs at different cut-offs for the finite-basis correction before iteration 0. |
| Interleaved NaCl (Na, Cl, Na, Cl, …), dry run with `ionic_constraints` on `Na 2` | `Cell Contents` lists Na 1–4, then Cl 1–4, keeping the input order within each species. `Na 2` is therefore input atom 3. |
| Explicit band path with symmetry-equivalent points and a repeated Γ, symmetry on | All 8 points kept, in input order, equal weights. No folding. |
| `max_scf_cycles 2`, `geom_max_iter 1`, dry run | `MAX_SCF_CYCLES<ELEC_CONVERGENCE_WIN` and `GEOM_MAX_ITER<GEOM_CONVERGENCE_WIN` errors |
| Libraries QC5, HARD, C19MK2; rSCAN with C19 | All completed. HARD took 30 s against 10 s for the others. rSCAN generates its potential in memory. |
| `--version`, `--help xc_functional` | 0.09 s each. A dry run takes ~9 s, most of it generating the potentials. |

The probe folders are in the session scratchpad
(`C:\Users\PIOTRR~1\AppData\Local\Temp\claude\d167f53b51f71adc\94f625ba-7596-4631-b5bd-87198fdba027\scratchpad`).
They are temporary. Several of them would make good test fixtures, so copy them out if
wanted.

## 3. Findings

### 3.1 Must be settled before implementation

**A. Every workflow needs a first run (§5.3).** The table gives seed `job` only to Single
point and Optimisation. EasyQM lets the user tick Bands only, DOS only, Frequencies only, or
any mix without either. Quantum ESPRESSO avoids this because `job.in` is always the SCF
([quantum_espresso.py:163-186](../src/EasyQM/Backends/Py/logic/engines/quantum_espresso.py#L163-L186)).

- Fix: `job` always runs. It is `task : singlepoint` when neither Single point nor
  Optimisation is ticked. The step strip then shows that run under the first ticked
  calculation, as with pw.x.
- One command per seed (`castep job`, `castep job-dos`). `input_files` returns two files
  per seed, so `steps()` must not loop over the file names.

**B. A stopped chain must reach the job as a failure (§4.3, §4.4).** The runner advances on
`self._process.poll() == 0`
([runner.py:131-132](../src/EasyQM/Backends/Py/logic/runner.py#L131-L132)), and
`Job._finish` checks `code == 0 and adapter.succeeded(self.output)` on the whole output
([job.py:306](../src/EasyQM/Backends/Py/job.py#L306)). If the runner merely stops launching
after a failed step, `poll()` still returns 0. Then a `succeeded()` that looks for
`Total time` finds the earlier step's line and reports **Completed**. The design defines
neither what CASTEP's `succeeded()` checks nor what the runner returns.

- Fix: when `step_succeeded` is false the runner ends the workflow with a distinct code
  (for example −2) and keeps the failed step's index, so that `stepStates` marks the right
  step. CASTEP's `succeeded()` also requires that every `==>` header is followed by its own
  `Total time`, so the whole-output check cannot pass on an earlier step's footer.
- `step_succeeded` must run after the step's log has been drained to the end. CASTEP writes
  `Total time` just before it exits.
- Stop takes precedence, as today.

**C. Work out the phonon method from the whole method, and switch the library on that
basis (§5.3, §4.7).** DFPT with D3 aborts (checked). CASTEP itself names the schemes it
supports for DFPT: OBS, JCHS, G06 and TS. Of the design's list, D3, D3(BJ) and MBD* are
therefore out.

- Fix: one adapter function, `phonon_method(method, options) -> 'dfpt' | 'fd'`. It returns
  DFPT only if all of these hold: Analytical is chosen, the library is norm-conserving,
  occupations are fixed, the dispersion is None, TS or G06, and the functional is not
  rSCAN. rSCAN is left out because the published capability table excludes meta-GGA DFPT;
  GPT saw it run here, so it is worth testing, but it should not be offered yet.
  `task : phonon+efield` is written only with DFPT. With an ultrasoft library it is a hard
  error (checked).
- The NCP19 switch should follow that function, not the Frequencies tick. Switch only when
  the rest of the method would give DFPT. With smearing or D3 the result is finite
  displacement anyway. NCP19 would then only make every run of the workflow slower (it
  needs a higher cut-off) and change the optimised geometry, for no IR in return.
- The warning text `NCP19 gives both` is then shown only when it is true. When something
  else prevents DFPT, the Frequencies group's one line names it ("D3 has no analytical
  second derivatives in CASTEP: finite displacement, no IR intensities").

**D. Atom order (§5.2, §5.3, §5.5).** CASTEP groups atoms by species and numbers them
within each species (checked). Two things in the design depend on this, and neither says
so:

- `%block ionic_constraints` addresses an atom as `species index-within-species`. Written
  in sample order, a fixed second Na pins the wrong atom.
- The parser returns `initial` and `final` in CASTEP order. `Sample.apply_optimisation`
  compares them in order with `at_positions`
  ([logic/sample.py:285-290](../src/EasyQM/Backends/Py/logic/sample.py#L285-L290)). For an
  interleaved sample the comparison fails, so the optimised geometry is silently never
  applied. Fixed atoms would be wrong as well.
- Fix: the adapter writes `positions_frac` grouped by species, keeping sample order within
  each species, and keeps the permutation. Constraints use the grouped indices. The parser
  maps atoms back with the inverse permutation, which it can rebuild from the element list
  of the sample, so `parse` needs no saved state.
- Write `lattice_cart`, never `lattice_abc`, so that CASTEP keeps the sample's orientation
  and the Cartesian coordinates compare.

**E. Reading an optimisation (§5.5).** Three CASTEP behaviours break the reader as
specified:

1. *Nothing to optimise.* Positions-only optimisation of a symmetric crystal (Si, NaCl,
   most CIF imports) prints `there is nothing to optimise - skipping relaxation` and no
   LBFGS lines (checked). The design would show an empty trace marked **not converged**.
   This is the most common demo case. Fix: treat it as converged with zero cycles, with the
   input as the final geometry and a note on the Summary card.
2. *Energies.* Each LBFGS iteration prints several `Final energy` lines (trial, line and
   quad steps). A variable-cell run first prints three more at different cut-offs for the
   finite-basis correction: −441.12, −441.17 and −441.21 eV here, against an iteration-0
   enthalpy of −441.22. The last `Final energy` (−441.1864) also differs from
   `LBFGS: Final Enthalpy` (−441.1769), because only the enthalpy includes the correction.
   Fix: the trace comes from the `LBFGS: finished iteration N with enthalpy=` lines, or
   from `job.geom`, which holds only the accepted frames (energy, enthalpy, cell,
   positions, forces, in atomic units). "Single point at the input geometry" is
   iteration 0. `final_energy` uses the same quantity as the last trace point, so the
   Summary's trace and final energy agree.
3. *Smearing.* The line is `Final energy, E =`, so a regex for `Final energy =` finds
   nothing. Fix: use `Final free energy (E-TS)`, which is what pw.x's `!` total energy is
   and what the forces belong to. With dispersion, use its `Dispersion corrected …` form.
   Write down this choice in `castep_output.py`.

**F. Spin and the spin `.bands` header (§5.2, §5.5).** `spin = multiplicity − 1` is only a
start value under smearing: `spin_fix` defaults to 10 SCF cycles, after which the spin
relaxes. Here 1 became 0.28 (checked). Quantum ESPRESSO fixes `tot_magnetization`.

- Fix: write `spin_fix : -1` with `spin_polarized`, so both engines mean the same by
  multiplicity.
- The `.bands` reader takes two electron counts, two eigenvalue counts and
  `Fermi energies` (plural, two values) for two spin components.
- The weights are doubled only with one spin component. Spin-polarised weights already
  match pw.x's one per channel.
- A `Fermi energy` line is printed for fixed occupations too (0.4189 Ha for Si). Set
  `Results.fermi_energy` only with smearing, because the Summary uses it to label a metal
  ([results.py:127](../src/EasyQM/Backends/Py/results.py#L127)).

### 3.2 Should be fixed, smaller

- **`environment()` needs the run settings (§4.2).** As declared it has no access to the
  Cores value. Make it `environment(settings)`. Also set `OPENBLAS_NUM_THREADS`: this build
  uses OpenBLAS, which may keep its own thread pool. Cores is disabled and fixed at 1
  ([MethodView.qml:153-157](../src/EasyQM/Gui/Pages/Method/MainContent/MethodView.qml#L153-L157)),
  so in practice both are 1. The log confirmed `This calculation will use 1 CPU core`.
- **Detection needs three changes that §6 does not list.**
  - `banner()` discards the exit code
    ([base.py:146](../src/EasyQM/Backends/Py/logic/engines/base.py#L146)). Add a variant
    that returns it, formatted as `0xC0000135`.
  - `_card_text` drops `detail` when `found` is false
    ([method.py:389-392](../src/EasyQM/Backends/Py/method.py#L389-L392)), so "does not
    start" would never show.
  - The file-dialog filter turns `castep.serial` into `castep.exe`
    ([method.py:163](../src/EasyQM/Backends/Py/method.py#L163)). Use `program + '.exe'`.
- **Iteration limits against convergence windows.** CASTEP rejects `max_scf_cycles` below
  `elec_convergence_win` (default 3) and `geom_max_iter` below `geom_convergence_win`
  (default 2) (checked). Either write smaller windows when the limits are small, or check
  the limits in `input_files` with a clear message.
- **`PSPOT_DIR` semantics (§5.2).** CASTEP treats `PSPOT_DIR` as a list of folders searched
  for bare file names, besides the run folder. "Each folder in `PSPOT_DIR`" is not how
  CASTEP reads it: files in a subfolder are not found unless that subfolder is itself on
  `PSPOT_DIR`. Recommended: copy the chosen files into the run folder and write bare names.
  The run folder is then self-contained, paths with spaces are no issue, and the project
  records exactly which potentials were used.
  - Match files by element with a separator, as `find_pseudopotentials` does for QE, so
    that C does not match Ca or Cl.
  - `.upf` is also accepted by CASTEP.
- **Choices that depend on the sample.** `capabilities()` takes no argument, and the Method
  part only receives the cell
  ([method.py:100](../src/EasyQM/Backends/Py/method.py#L100)). The `PSPOT_DIR` filter
  ("a file for every element") needs the elements. Add a `pseudopotentials(elements)` call
  or similar, re-evaluated on every sample change. The current value must be checked again
  when the list changes.
- **Writing the library.** A single word in `%block species_pot` sets the library for every
  species (from `--help species_pot`). That is simpler than one line per element for the
  built-in libraries.
- **Engine choice (§4.1 against decision 3).** §4.1 picks the first found usable engine
  when there is no preference. Decision 3 says Quantum ESPRESSO until the user clicks
  CASTEP. The two differ on a machine with only CASTEP installed. I would keep §4.1 and
  reword decision 3 to say "when both are found".
  - Also decide what happens when the preferred engine is not found while another is.
    Probably: the found one becomes active, and the preference stays saved.
- **An optimisation that did not converge still feeds the children.** The capped run ended
  with `Total time`, so `step_succeeded` is true and bands and DOS run on the unconverged
  geometry. That is what Quantum ESPRESSO does today, so it is consistent. Still, write the
  rule down: continue, and mark the Optimisation step not converged.
- **Child inputs written before the parent ran.** The band path and the DOS grid are
  computed from the input cell. With fractional k-points this only goes wrong if the
  optimisation changes the lattice type, which my perturbed run did. The parser names the
  points from the cell in `.bands`, so after such a change the jumps are lost. Quantum
  ESPRESSO has the same limit. I would accept it for version one, and record it in the
  design rather than build input generation at step boundaries.
- **Frequencies table.** CASTEP applies the acoustic sum rule at Γ itself (checked), so
  "the three lowest |ν| are the acoustic modes" matches what the QE parser does after
  dynmat.x. That is acceptable.
  - Specify that with finite displacement `ir_intensity` is `None`. There are only Y/N
    flags, and they must not be read as intensities.
  - For polar crystals under `phonon+efield`, say that the first table is the one without
    LO–TO splitting (the TO modes), which is what an IR spectrum uses.
- **Disk.** Every child writes `.check`, `.castep_bin`, `.orbitals` and `.cst_esp`. The
  children's checkpoints are never read, so `write_checkpoint : none` for the bands and DOS
  runs saves disk and time.
- **Provenance.** `configuration()` hashes the method and settings but not the engine
  ([job.py:44-58](../src/EasyQM/Backends/Py/job.py#L44-L58)). Two engines now run crystals,
  so add the adapter name and the effective potential library.
- **Shared `job.out`.** The child's inherited handle shares the file offset with the
  parent's on Windows and POSIX, so nothing is overwritten. Only interleaving is possible,
  from a gfortran runtime error on stderr. The fallback in §4.3 is cheap. I would make it
  the design (CASTEP's stdout and stderr to `job.stdout`, appended to `job.out` at the end
  of the step) and drop the "to verify" item.

### 3.3 Correct as written (checked)

- Exit code 0 on failure, `.err` as the reason, a benign `.err` after a completed phonon
  run, no `Total time` on failure.
- Continuation from a single point and from a variable-cell optimisation, for both DOS and
  bands. The children use the optimised cell.
- Explicit band path: no folding by symmetry, order kept, repeated Γ kept.
- `.bands` units: cell in bohr, energies in Hartree.
- The criteria table (dE/ion, |F|max, |dR|max, Smax) and CASTEP's default tolerances
  (2e-5 eV, 0.05 eV/Å, 1e-3 Å, 0.1 GPa).
- All five on-the-fly libraries, and rSCAN with C19.
- Detection is fast enough to stay synchronous.

## 4. On the GPT review

I agree with most of it, but its first blocker does not reproduce, and some items are
general hardening rather than CASTEP problems.

| GPT finding | My view |
|---|---|
| **Blocker: DOS continuation fails with `corrupted GENERAL block`** | **Not reproduced.** Its exact recipe completed here, and so did variable-cell optimisation → DOS and bands. The cause on its side is unknown, perhaps a `.check` read before the parent had finished writing it. Keep its recipe as a regression fixture. Do not redesign around `reuse` or independent runs. |
| **Blocker: D3 + NCP19 + fixed occupations selects DFPT** | **Confirmed.** I would call it high rather than blocking, because the run fails cleanly and `failure_reason` carries CASTEP's clear message. The fix (3.1 C) is still needed. |
| **Blocker: the success boolean and exit code do not reach the job** | **Agree** (3.1 B). |
| High: child inputs describe the initial lattice | Partly. Fractional k-points keep the path right unless the lattice type changes. Quantum ESPRESSO has the same limit. Record it, don't build for it now. |
| High: atoms grouped by species | **Confirmed** (3.1 D). |
| High: parsers lose LO modes, soft modes, spin Fermi levels, IR availability | Spin Fermi levels **confirmed**. Unavailable IR: agree on `None`, but my finite-displacement run printed Y/N flags, not "numeric zeros". Soft modes: low risk, because CASTEP applies the sum rule. LO modes: not tested; documenting the first table as TO is enough for version one. |
| §2 every checkpoint needs a producer, one command per seed | **Agree** (3.1 A). This is the most important item GPT found. |
| §2 separate termination, convergence and continuation | Agree. The "nothing to optimise" case is **confirmed** (3.1 E1). |
| §2 one writer for the aggregate log | The overwrite risk is not real (shared offset), but a separate capture file is the simpler design anyway. |
| §3 effective phonon method from the whole method | **Agree** (3.1 C). It applies to the library switch as well. |
| §3 potential folders: search path, prefixes, staging | Agree. Copying into the run folder settles most of it. |
| §3 restoring the previous library; the route for element identities | Agree. `capabilities()` has no sample. Also cover reset and engine switching. |
| §3 spin under smearing; iteration windows | Both **confirmed**. |
| §3 constraint indexing, symmetry with fixed atoms | Indexing confirmed. With symmetry on, CASTEP accepted constraints in a dry run. The design's "no symmetry when an atom is fixed" is the cautious choice and matches QE's `nosym`. |
| §4 accepted frames, energy definitions | Agree, plus the finite-basis detail (3.1 E2). "The capped run printed no `Cell Contents`" did not happen in my 30-step capped run: the final block had both the cell and the positions. Its 2-step run may differ. |
| §4 match coordinates before applying them | Agree (3.1 D). The rest of its point about the apply guard (lattice, charge) applies to every engine. |
| §4 validate the whole eigenvalue dataset; qualify the gap | Agree on units, spin and counts. The gap rules are the shared `band_edges` code and apply to QE too. The `Fermi energy` line on an insulator is **confirmed**, so it must not mark a metal. |
| §5 Windows filter `castep.exe`; `banner` drops status; card drops detail | All three **confirmed** in the code (3.2). |
| §5 engine selection truth table | Agree (3.2). |
| §5 pass run settings explicitly | Agree (3.2). |
| §5 cache help output by executable identity | Overkill. The probe takes 0.09 s and `redetect()` already runs after a path change. |
| §5 GUI and assistant enforce Raman differently | Partly wrong. The QE adapter also refuses Raman when it writes the input ([quantum_espresso.py:208-209](../src/EasyQM/Backends/Py/logic/engines/quantum_espresso.py#L208-L209)), so Run fails with a message. Greying out the checkbox would be nicer, but it is not a CASTEP issue. |
| §5 engine missing from the configuration hash | **Confirmed**, low impact (3.2). |
| §5 a failed second preparation shows the old results | True, but already the case today: `_relay_results` parses the previous output ([py_backend.py:194](../src/EasyQM/Backends/Py/py_backend.py#L194)). `read_results` does not make it worse. A separate fix for all engines. |
| §6 acceptance tests | The 31-subset planner test is cheap and worth having. Of the rest, the fake-process scheduler tests and the real two-seed and D3 cases come first. The full UI matrix can wait. |

## 5. Changes I would make to the design

1. **§5.3 table:** `job` always runs; `singlepoint` when neither Single point nor
   Optimisation is ticked. Add the atom grouping and constraint indexing rules. Add
   `spin_fix : -1`. Add `write_checkpoint : none` for the spectral runs.
2. **§5.3 Frequencies:** replace the two-condition rule with `phonon_method()` (3.1 C), and
   key the NCP19 switch and its warning to it.
3. **§4.3/§4.4:** add the runner's failed-step code and index. Define CASTEP's
   `succeeded()`. Drain the log before checking it. Send CASTEP's stdout to `job.stdout`.
4. **§4.2:** `environment(settings)`, with both thread variables.
5. **§5.4/§5.5:** handle "nothing to optimise"; take the trace from the LBFGS lines or
   `.geom`; specify which energy (free energy, the corrected enthalpy for the trace); read
   the spin-resolved `.bands` header; set the Fermi energy with smearing only; set IR to
   `None` with finite displacement.
6. **§5.1 and §6:** add `banner()` with the exit code, `_card_text`, and the filter fix to
   the files touched.
7. **§5.2:** `PSPOT_DIR` files are copied into the run folder. A sample-aware
   pseudopotential list. Check the iteration limits against the windows.
8. **§9:** reword decision 3 as "when both are found". Add the rule for an optimisation
   that did not converge.
9. **§7 tests**, beyond those listed: Bands-only and DOS-only workflows; a failed child
   after a successful parent ends **Failed** with that child named; D3 with Analytical
   gives finite displacement; interleaved NaCl with one fixed atom (constraint indices,
   geometry applied back); symmetric Si positions-only optimisation counts as converged;
   variable-cell energies consistent between trace and final energy; smeared and
   spin-polarised `.bands`; iteration limits of 1.
10. **§8 order:** move "Single point and optimisation" ahead of the runner's log-following
    work only if wanted. A single-seed job needs `Step.log` already, so the order as
    written is fine.
