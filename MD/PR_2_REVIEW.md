# Review of PR #2: "added EOM/TDDFT for molecular systems"

- **PR:** https://github.com/rozyczko/easyqm/pull/2, `excitations` → `main`
- **Commits reviewed:** `b10ca62` (the feature) and `0574491` (merge of `main`, which brings in PR #1). Line numbers below are at `0574491`.
- **Size:** 26 files, +961 / −39.

## Status of the fixes

**Findings 1, 2, 3 and 7 are fixed** in the working tree of `excitations`. The fixes are not committed yet.
- **Diff:** 5 files, +42 / −17.
- **Tests:** one new test and two updated, which bring the total to 302, all passing. Run against the PR as it stands, all three fail.
- **Real ORCA runs:** the three affected scenarios ran again, in a fresh folder. Each finishes with exit code 0 and gives the right ground-state values and excitations.
- **Lint and GUI:** ruff passes under the `ci` configuration. A headless load of the application shows no QML warnings.
- **Findings 4, 5 and 6** are still open.

Each fixed finding below ends with a **Fixed** line that says what changed.

## Verdict

**Approve after fixing finding 1.** Finding 2 should be fixed too, but it can go in a follow-up.

The design holds up:
- The excited-state job runs as a second ORCA process, so it does not inherit settings through `$new_job`.
- Parsing splits the output at the second process's banner, so the excited-state "final energy" does not overwrite the ground-state one.
- The rows a sample's kind does not allow are greyed with a reason. That works in the GUI, in the workspace snapshot and in the assistant's tools.

The real ORCA 6.1 runs confirmed that the generated inputs are right, apart from finding 1. This covers TD-DFT with and without TDA, triplets, CIS and RPA with HF, EOM-CCSD with RHF and UHF, EOM-CCSD with CPCM, and the open-shell orbital window. The parser read every one of those outputs correctly.

## What was checked

| Check | Result |
|---|---|
| Tests at the PR head | 301 passed |
| Merge into `main` | GitHub reports it as mergeable. `main` is already merged into the branch. |
| `ruff check` with the `ci` branch's configuration | One new finding, in `tests/test_assistant.py` (finding 6). |
| CI | Not run. The workflow is only on the `ci` branch, not on `main`. |
| CodeRabbit | Skipped: it hit its free review limit. |
| Real ORCA runs | 10 scenarios on water and the OH radical with ORCA 6.1 (`D:\ORCA`). The inputs came from the PR's `input_files`. They ran the way the app's runner runs them: one process after the other, the next only after exit code 0, with one output file. The results went through `parse`. The script is `orca_excited_runs.py` in the session scratchpad. |

The ORCA runs:

| Scenario | Outcome |
|---|---|
| Optimisation, then TD-DFT/TDA | Correct. The ground-state energy comes from the optimisation, not from the excited job. The excitations match the fixture. |
| Single point, then EOM-CCSD (with D3BJ in the method) | Correct. The excited job drops D3BJ and RIJCOSX, as intended. |
| TD-DFT alone; triplets with full TD-DFT; CIS and RPA with HF | The excitations are correct, but there are no ground-state values (finding 2). |
| OH with UKS and an orbital window (occupied 2, virtual 4) | Correct. ORCA used the alpha orbitals 3..4 → 5..8 and the beta orbitals 2..3 → 4..7, which is what was meant. |
| OH with UHF EOM-CCSD; water with EOM-CCSD and CPCM(Water) | Both correct. ORCA accepts EOM-CCSD with CPCM. |
| **Single point at the input geometry, optimisation, then excited states** | **Fails (finding 1).** |

## Findings

### High

**1. After a single point at the input geometry and an optimisation, the excited-state job cannot find its geometry**
- **Where:** `logic/engines/orca.py:168`
- **Problem:**
  - The excited job reads `* xyzfile … job.xyz`.
  - When the single point runs at the input geometry, the optimisation is the second job of `job.inp`, after `$new_job`. ORCA names that job's files `job_job2.*`, so the optimised geometry is in `job_job2.xyz`.
  - ORCA then stops in the excited job with `CANNOT OPEN FILE job.xyz`, exit code 64, after the whole optimisation has run.
  - The app reports the run as failed, so nothing wrong is shown. But the combination can never succeed: the user chooses "Single point: input geometry", ticks optimisation and excited states, and the run always fails.
  - No test covers this: `test_excited_states_run_last_in_their_own_process_on_the_optimised_geometry` only has an optimisation.
- **Verified:** with ORCA 6.1. Changing the line to `job_job2.xyz` makes the job finish normally, with the same excitations as the plain optimisation run (7.535, 9.429 and 9.935 eV).
- **Fix:** name the file after the job that optimises. For example: `stem + ('_job2' if separate_single_point else '') + '.xyz'`. Add a test with `single_point.geometry = 'input'`.
- **Fixed:**
  - The excited job now reads `job_job2.xyz` when the single point runs at the input geometry.
  - New test: `test_excited_states_after_an_input_geometry_single_point_read_the_second_job_geometry`.
  - The scenario now runs to the end in ORCA.

### Medium

**2. A run with only "Excited states" ticked shows no ground-state values**
- **Where:** `logic/engines/orca_output.py:58-67`
- **Problem:**
  - When excited states are the only step, `job.inp` is the excited job. Its banner is at the top, so `ground = output[:split]` is only the header.
  - The final energy, HOMO, LUMO, gap and dipole all come back as `None`, although the output contains the SCF energy, the orbital energies and the dipole.
  - The Summary page then shows the "Lowest excitation" tile and nothing else.
  - This happened in all six runs above that had excited states alone.
  - `test_singlets_and_triplets_come_from_the_electric_dipole_table` asserts `final_energy is None`, so the test locks this behaviour in.
- **Fix (either):**
  - When there is no earlier process, read HOMO, LUMO and the SCF energy from `output[:start.start()]`. The SCF energy is the `Total Energy  :` line; `FINAL SINGLE POINT ENERGY` holds E(SCF) + ΔE of root 1. Read the dipole from the whole output.
  - Or, simpler: when excited states are ticked alone, always write a ground-state `job.inp` (a single point). The extra SCF is cheap next to TD-DFT or EOM-CCSD, and parsing needs no special case.
- **Fixed** with the second option:
  - `job.inp` is always written. With excited states alone it is a plain single point, titled "Single point energy", and the excited job always goes to `excited.inp`.
  - The parser needed no change. The test that asserts `final_energy is None` still holds: it parses the excited job's output alone, and that energy must never be taken.
  - `test_excited_states_alone_or_after_a_single_point` now expects the two files.
  - In ORCA, water with TD-DFT alone now reports the final energy, HOMO, LUMO and dipole. So does OH with UHF EOM-CCSD.

### Low

**3. The orbital-count tooltips never show**
- **Where:** `Gui/Pages/Calculations/Sidebar/Basic/Groups/ExcitedStates.qml:48, 61`
- **Problem:** the tooltips are set with `ToolTip.text`, but `EaElements.TextField` has no tooltip of its own. Unlike `EaElements.CheckBox` and `TableViewLabel`, it never sets `ToolTip.visible`. These tooltips are the only place in the GUI that says what the counts mean and that 0 leaves the choice to ORCA.
- **Fix:** add `ToolTip.visible: hovered && ToolTip.text !== ''`, or put a short `MinorLabel` under the two fields.
- **Fixed:**
  - Both fields now have `ToolTip.visible: hovered && EaGlobals.Vars.showToolTips`. The second condition follows the app's tooltip setting, as the EasyApp elements do.
  - There is no automated test, since this is QML.

**4. On a greyed row, the reason tooltip probably does not show**
- **Where:** `Gui/Pages/Calculations/MainContent/CalculationsView.qml:96, 129`
- **Problem:** `enabled: false` on the delegate also disables its labels. Qt Quick does not send hover events to disabled items, so the `HoverHandler` of `TableViewLabel` most likely never fires. That would make the new `ToolTip.text: text` dead on exactly the rows that carry a reason, and the description and results tooltips too.
- **Impact:** little, because the reason is also shown as the notes text.
- **Unverified:** a headless hover probe could not drive hover even on an enabled label, so it settled nothing. Check by hovering a greyed row in the app.

**5. `succeeded` passes if any one of the ORCA processes ended normally**
- **Where:** `logic/engines/orca.py:177-178`
- **Problem:**
  - With two processes, the output holds the first one's `ORCA TERMINATED NORMALLY` even when the second fails. In the finding 1 run, `succeeded` returned `True`.
  - The app is right today only because the runner reports the failing process's exit code.
- **Fix:** require one `ORCA TERMINATED NORMALLY` per banner, so the check does not depend on the exit code alone.

**6. Import order in `tests/test_assistant.py`**
- **Where:** `tests/test_assistant.py:32-34`
- **Problem:** the merge left `from Backends.Py.logic.results import Excitation` and `ExcitedStates` between the two `claude_backend` imports. Ruff's I001 flags it under the `ci` configuration, so the lint job will fail once `ci` is merged.
- **Fix:** move `describe_error` up beside the other `claude_backend` imports.

**7. Near-degenerate ground states give a meaningless "Lowest excitation" tile**
- **Where:** `Backends/Py/results.py:120`
- **Problem:**
  - For OH with UHF EOM-CCSD, root 1 is at 0.009 eV. It is the other half of the degenerate ²Π ground state, which UHF splits.
  - The tile then reads "0.009 eV · 137760 nm". The same happens with UKS TD-DFT, where root 1 is at 0.378 eV.
  - The numbers are what ORCA computed, so this is a presentation question. One option: leave the wavelength out below about 0.5 eV.
- **Fixed:**
  - `Excitation.wavelength` is now `None` below 1 eV (`WAVELENGTH_FROM_EV` in `logic/results.py`).
  - Such a root therefore has no wavelength in the tile, the table or the assistant's snapshot, and no stick in the spectrum. It would otherwise stretch the wavelength axis to over 1000 nm.
  - `test_results_of_excited_states` covers it.

### Notes, no action needed

- **The ECP check is conservative.** `excited_states_problem` refuses orbital windows from Rb on, whatever the basis. With the def2 sets that is right. As far as I know, ORCA's plain cc-pVDZ and cc-pVTZ also stop at Kr, but I did not check that.
- **The workspace imports an ORCA function directly.** `workspace.py` imports `excited_states_problem` from the ORCA adapter and uses it whatever engine is active. That is fine while ORCA is the only engine for molecules, but it belongs to the adapter once a second molecular engine arrives.
- **EOM-CCSD has no size guard.** Benzene at def2-TZVP is allowed, and its cost is a choice for the user.
- **Types are mixed in the snapshot.** `results.excited_states.items` gives `energy_ev` as a number but `wavelength_nm` and `f` as text. It is harmless for the model, but not consistent.

## Tests

The new tests are good and focused:
- input layout and process split;
- the TD-DFT options and orbital window, checked against benzene's orbital count;
- EOM-CCSD on the HF reference;
- the refusals;
- parsing of each table kind, including the triplet table and EOM's left-right strengths;
- the greyed rows through the backend relay;
- the assistant's tool paths.

Missing at the PR head (both now covered by the fixes):
- **The finding 1 combination:** single point at the input geometry, optimisation, then excited states.
- **Ground-state values from an excited-only run** (finding 2). The current test asserts the opposite.

## Done well

- **The second process is justified.** The module docstring says why it is needed: `$new_job` inherits D3BJ, which EOM-CCSD refuses. Running it through `commands` reuses the runner's chaining instead of adding a mode.
- **Parsing is careful:**
  - EOM-CCSD prints three dipole tables; the parser takes the last one, the left-right strengths.
  - The "CIS" header is used for full TD-HF too, so the method is named from the results header instead.
  - The guess roots of open-shell EOM are skipped.
  - Negative zero is guarded.
- **There is one source of truth for availability.** `Calculations.unavailable()` drives the GUI row, the selection filter, the snapshot and the tool refusal. Changing the kind of sample unticks the row and does not re-tick it later, and tests cover both.
- **The `configuration()` digest is generic.** It now iterates over `CalculationType`, so the next calculation type cannot be forgotten in it.
