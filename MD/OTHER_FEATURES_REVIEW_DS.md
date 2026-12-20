# Review of `OTHER_FEATURES_LIST.md` (second opinion)

20 December 2026 · [OTHER_FEATURES_LIST.md](OTHER_FEATURES_LIST.md) · [OTHER_FEATURES_REVIEW_GPT.md](OTHER_FEATURES_REVIEW_GPT.md)
Checked against branch `castep` at `418e273`, working tree clean apart from untracked notes.

## Verdict

**The inventory is good; the "where EasyQM stands" section is not.** The 83 rows in §4 are a
useful, unusually complete survey of what the six packages offer, and I found no §4 row whose
*existence* in those products I could contradict. But §3 — the table that is introduced as
"checked against the code" — is wrong in four rows and imprecise in six (§2 below), and the
errors run in both directions: the display-style row overstates the gap by calling built
features missing, the PBEsol row overstates what the engine offers, and the thermochemistry row
understates the effort. Fix §3 before §4 is used to plan anything.

The GPT review is largely right, and the checks it reports reproduce exactly. I confirmed its
headline finding (a user cannot reopen what they just ran), its test count, its fixture numbers
and its completion-marker finding, and I could resolve the one question it left open (the
PBEsol note describes an unmerged branch). It is, however, not the last word: it misses the
display-style error entirely, over-corrects on two rows, and its own §5 re-plans the work
without ever saying how big anything is. Neither document contains a single measurement of
how long a job takes, so neither can support the claim that one core is impractical.

Three changes would improve the pair most:

1. **Rewrite §3 from a re-run check, not from memory.** Display styles and the measure button
   are the two places where the list understates what exists; PBEsol is the one place where it
   overstates it.
2. **Add the reliability layer as explicit rows.** Persistence, provenance, re-open and
   staleness are absent from all 83 rows, and they are the reason the first-release gap is not
   "compare two jobs".
3. **Anchor the effort scale.** "S = days" is not a unit. Say "S = one sitting, one file, tests
   touched: the Preview input button", and give each S an example from the list itself.

## 1. What I checked, and what came back

Read-only checks, all on this checkout. The full suite passes (432 tests, 43 s, `ai` env).

| Check | Result |
|---|---|
| Row count in §4 | 83, as the GPT review states. Per section: 18 / 16 / 24 / 14 / 11 |
| Rows whose "Seen in" is exactly `all` | 13, as stated |
| Nine modules the GPT review names | 283 passed, as stated |
| Silicon fixture read twice (`tests/data/castep/si`) | −16.198916 Eh, modes 4, 5, 6 both times; bands and DOS only with the folder. Exactly as reported |
| ORCA log with normal termination, then an incomplete cycle | `succeeded()` → True |
| QE log with `JOB DONE.`, then a truncated second step | `succeeded()` → True. The gap is not ORCA-specific |
| PBEsol in this checkout | Not present. It is commit `c130fea` on branch `PBEsol`, an ancestor of neither `castep` nor `main` |
| Viewer display styles | `ballstick`, `wireframe` and `spacefill` all implemented and bound to toolbar buttons |
| Viewer measure button | Disabled, although the selection readout already prints distance, angle and dihedral |
| Empty Summary panels | Export, Units, Report **and Output** are bare `Column`/`Rectangle` |
| Qurcuma feature set | Its own README documents MD, snapshots-as-undo, RMSD overlay, copy/paste, clash detection, remote SSH, a JavaScript script dock, a command palette and an LLM assistant with tool approvals |

## 2. Errors in the list

### Wrong

| § | Claim | Evidence | Correction |
|---|---|---|---|
| 3, 4.3 | "PBE and PBEsol libraries for QE" | `quantum_espresso.py:80` advertises `('PBE', 'PBE')` only and selects one pseudo folder | The PBEsol work is real but lives on branch `PBEsol` (`c130fea`), unmerged into `castep` or `main`. Write "PBE only; a PBEsol library per functional exists on an unmerged branch". The functional actually used still comes from the UPF headers, so a method report must not print the GUI label as the functional |
| 4.2 | "Display styles: space-filling, sticks, wireframe, coordination polyhedra … 3, S–M" | `StructureView.qml:26` defines `style` as `'ballstick' \| 'wireframe' \| 'spacefill'`; lines 485–507 are the three bound toolbar buttons | Three of the four already ship. Only **coordination polyhedra** is missing, and that one is the whole difficulty. §3's "other display styles" is likewise wrong. This row should be one line: "Coordination polyhedra, 3, S–M" |
| 4.1 | "Undo and redo … all edits already go through `Sample` methods" | True of the proxy class `sample.py` (`setAtomPosition`, `add_atom`, `remove_atoms`, `set_atoms_fixed`), false of `logic/sample.py`, which the adapters and `apply_optimisation` call directly | Say which one. The GPT review's objection is about scope, not existence: a stack in the proxy misses the direct `atom.fixed` writes and the optimisation result. Also: the assistant's revision counters in `workspace.py` must be bumped by an undo, or the LLM's stale-state guard (`workspace.py:437`, `assistant.py:363`) will start refusing valid edits |
| 4.5 | "Thermochemistry at a chosen temperature and pressure, recomputed without a new job — 3, S" | `elements.py` carries symbols and covalent radii only; there is no atomic mass anywhere in the package. `%freq Temp/Pressure` is baked into the ORCA input (`orca.py:157`) | Not S. It needs a mass table, rotational symmetry numbers, electronic degeneracy and a standard state before it can recompute anything. The GPT review lists the physics but misses the missing mass table, which is the concrete blocker. Note this one makes the gap look *smaller* than it is |

### Imprecise

| § | Claim | Note |
|---|---|---|
| 4.4 | "Parallel local runs — 5, S" | Not S for all three engines, but **S for CASTEP alone**: `castep.py:250` already returns `OMP_NUM_THREADS`/`OPENBLAS_NUM_THREADS` from `settings.cores`, and the only things stopping it are the disabled field (`MethodView.qml:156`) and the hardcoded word "serial" in `job.py:221`. ORCA needs `%pal` and a full executable path; QE needs an MPI launcher. Split the row and lead with CASTEP: days, not a sprint across three engines |
| 4.2 | "Vibrational mode animation — S–M … eigenvectors from ORCA `.hess`, QE `dynmat` output, CASTEP `.phonon`" | `dynmat.x` prints frequencies and IR/Raman intensities, not eigenvectors, by default. Either enable `q2q`/the dynmat eigenvector output or drop QE from the S–M claim. ORCA `.hess` and CASTEP `.phonon` are genuine sources |
| 4.4 | "Import of finished output folders — S–M — the three parsers exist" | Only `CastepAdapter.read_results` is folder-aware (`castep.py:279`); the base returns `parse(output)` unchanged (`base.py:176`). There are no ORCA or QE output fixtures in `tests/data` at all — only `castep/`. Correct to "the CASTEP reader is folder-aware; ORCA and QE are log-only" |
| 4.2 | "Optimisation movie — S–M" | The CASTEP reader already parses every frame and throws all but the last away (`castep_output.py:_last_frame` returns `frames[-1]`), so it is S there. ORCA and QE retain only initial and final (`Optimisation.initial/final`), so it is M for them |
| 3 | "Viewer … distance, angle and dihedral of the selection" | Correct, but the ruler toolbar button next to the style buttons is `enabled: false` with "not available yet" (`StructureView.qml:518–520`). A disabled control for a working feature is worse than a missing one: it tells the user the feature does not exist. Same class of defect as Preview input, Save inputs and Animate selected mode, and the list does not mention it |
| 4.3 | "Atomic charges … ORCA and CASTEP print them by default — 3" | The physics is right (ORCA Mulliken/Löwdin/Mayer; CASTEP Mulliken, Hirshfeld on request), but the row is under-rated at 3 and over-simplified at "this is parsing". Charge and bond-population tables are the first thing a chemist opens after a geometry, and no parser reads them today — the `si` fixture is a trimmed log with no population table, so the reader has to be written. I would put it at 4 and keep it in step 1 |

### Unverifiable, and one of them should not have been asserted

* **Qurcuma.** The list's §2 note assumes Qurcuma is the Qt front end to Curcuma. That is now
  confirmed: it is Conrad Hübler's GPL-3.0 Qt/C++ application. But the assumed feature set is
  too thin. Its README documents MD and optimisation with mouse-grab forces, thermostat
  choice, snapshots-as-undo, RMSD overlay, copy/paste, clash detection, remote SSH computing,
  a JavaScript script dock with a macro recorder, a command palette, VR output **and an LLM
  assistant with a tool-approval policy**. Two consequences:
  * "none of the six packages has an equivalent" is false. Speech is the differentiator; say so.
  * Qurcuma already covers several rows the list attributes only to commercial software
    (RMSD overlay, undo, remote submission, scripting). It is the closest thing to a peer, and
    §2's "what to learn from it" cell does it a disservice.
* **HyperChem "ageing".** Replace with the version reviewed; the list cites no version for any
  product, which is what makes the "seen in" column unfalsifiable.
* **"MD in all but Av".** I could not retrieve the Avogadro page the GPT review cites, so I
  cannot confirm or deny its correction. Mark the row unverified rather than repeating it.
* **"Nothing beyond toy systems is practical on one core".** No timing exists anywhere in the
  three documents. It is probably true and it is not evidence. Either measure one CASTEP
  coarse-basis Si run and one ORCA def2-TZVP frequency job, or delete the clause.

## 3. What the list gets right

Worth saying, because most of it is right and a review that only lists errors misleads:

* §3's Structures and Results rows are accurate, including the awkward ones (bonds from
  distances, one local job, empty Export/Units/Report/Output). The Calculations and Methods
  rows are accurate apart from the PBEsol claim; the Viewer row is accurate apart from the
  display styles.
* The distinction between what is on screen and disabled and what is absent is drawn correctly
  for Preview input, Save inputs, Cores and Animate selected mode — it just misses the ruler
  button, which is the fifth member of that set.
* The dependency ordering in §5 is sound: job history before scans, scans before NEB, bonds
  before drawing. That is the hardest part of a roadmap and it is right.
* §6's four design consequences are correct, and the third one ("bonds must become data") is
  the single most useful sentence in either document. `find_bonds` is a distance test with no
  order, and every builder feature dies on that.
* The "not recommended" list is disciplined and correctly short.

## 4. Assessment of the GPT review

### Reproduced, so keep

* **One job per project is a misreading of the code.** `runner.py:67` creates `runs/001`, `002`;
  `project.json` holds no atoms, cell, charge, method or options (`logic/project.py:134`). The
  review's replacement wording is correct and should be adopted verbatim.
* **Summary → Output is empty too.** It is a bare `Rectangle`. The list's "raw output" is the
  Method page log only.
* **`_frontier_orbitals` reads the first spin table** (`orca_output.py:104`), so a level diagram
  built on it would be wrong for every open-shell molecule. Good catch, and it applies to the
  HOMO–LUMO tile that already ships.
* **The QE DOS grid multiplies every axis** (`quantum_espresso.py:227`), so a vacuum axis set
  to 1 becomes 2. This matters the moment a slab builder exists, and it is invisible today
  because there is no slab builder.
* **A detached process will not continue a CASTEP workflow.** `job.py:116` stops on quit and
  the runner launches the child seeds itself, so "detach and re-attach" is a redesign, not a
  switch.
* **Per-step completion is unchecked for ORCA and QE.** I extended the finding: a QE log with
  `JOB DONE.` followed by a truncated `job-bands` step also reports success. The review's
  phrasing ("zero-exit or imported incomplete logs") understates it, because QE's
  `succeeded()` is satisfied by any `JOB DONE.` anywhere in the text, and ORCA's by any normal
  termination banner, so neither says anything about the steps that came after.

### Over-corrected

* **Charges.** "The blanket defaults claim is wrong" is too strong. CASTEP writes an
  `Atomic Populations (Mulliken)` table into its `.castep` output, and ORCA writes
  Mulliken/Löwdin/Mayer tables; only Hirshfeld is opt-in on both. The narrow, useful correction
  is the one in §2: name the scheme, check the charge sum and the atom order, and keep computed
  bond populations separate from editable bond orders. That last distinction is excellent and
  the list should absorb it.
* **"Each costs more than steps 1 and 2 combined has no supporting estimate."** True, but the
  same objection applies to the review's own §5, which introduces a five-item release plan with
  no sizes at all. Neither document is entitled to the complaint.
* **The review invents a defect it does not have.** It says the list's ranking "implies a
  numerical value per effort" that is unsupported. §5 opens with "Ordered by attractiveness per
  unit of effort, with dependencies respected" — the ordering is explained, it is just not
  quantified. Ask for numbers, not for the claim to be withdrawn.

### Missed

* The display-style error (§2 above), which is the clearest factual defect in the list and the
  one that most changes the plan: three of those four "missing" styles are already built.
* The disabled ruler button next to a working measurement readout.
* The absent atomic-mass table, which is what makes the thermochemistry row's "S" wrong.
* That `workspace.py` already contains a 20-tool, JSON-schema-typed action API with approval
  and staleness handling. The list rates "Python scripting of the workflow — 3, M" and says
  "the `logic` package is free of Qt, so most of an API exists". In fact the API exists in a
  stronger form than that, aimed at the LLM. Exposing it to users is S–M, not M, and it is the
  cheapest scripting story available.

## 5. What both documents miss

These are absent from all 83 rows, from §5, from §6 and from the GPT review's replacement plan.

1. **Nothing persists parsed results.** Every state change re-parses the log
   (`py_backend.py:206`). There is no `results.json`, no `runs/001/results.json`, no record that
   a run's files were deleted. Combined with the empty project file this is why re-opening is
   broken — and it also means "import of finished output folders" cannot simply rebuild the UI
   from a stored summary, because no summary is ever stored.
2. **Provenance is a dict in memory.** `job.record` holds the engine, method line, calculation
   names and a configuration hash; it dies with the window. The list's §6 says results need
   files, which is right, but not that the *record* of what produced them needs one too.
3. **The licence boundary is a design constraint, not a footnote.** EasyQM is BSD-3. Open Babel
   is GPL-2 and Qurcuma is GPL-3. The list mentions "without RDKit the builder needs Open Babel
   (GPL)" but does not draw the consequence: Open Babel can only ever be a subprocess, never an
   import, so the RDKit-or-nothing choice in §7 is real and should be answered before §4.1 is
   planned. Same for anything learned from Qurcuma: ideas yes, code no.
4. **Atomic masses do not exist in the code.** `elements.py` is symbols plus Cordero radii.
   Anything thermochemical, any isotope decision, any mass-weighted displacement and any
   reduced-mass argument needs that table first. It is a one-file, one-hour task and it blocks
   three rows.
5. **Cheap features nobody listed.** From the Qurcuma comparison and from the existing code:
   * a **command palette** (fuzzy search over the app's actions) — absent from the list, S, and
     it is the single cheapest way to make a feature-rich GUI feel navigable;
   * **copy/paste/duplicate atoms**, which the list's draw-tool row assumes but never asks for
     separately;
   * **clash / close-contact detection**, which the list has only as "hydrogen bonds and close
     contacts — 2, S" and which is more useful as a validity warning than as a display;
   * **"duplicate run with changed settings"**, which the GPT review does mention and the list
     does not.
6. **Both documents treat "another package has it" as evidence of demand.** The list's own
   scale says 5 = "expected by nearly everyone". Nothing in either document measures
   expectation. For a first release the honest proxy is: what does a user hit in the first ten
   minutes? That is the Preview/Save/Output/Cores/Export cluster, and both documents rank it
   correctly — but by intuition, not by evidence, and they should say so.

## 6. Revised ratings for the headline ten

Keeping the list's scale. "Δ" is my change and the reason.

| # | Feature | List | Mine | Δ |
|---|---|---|---|---|
| 1 | Input preview and "Save inputs" | 5, S | 5, **S** | Confirmed. `input_files()` already returns exactly the dict `job.py:199` writes, so preview and save are the same call with the runner skipped. The only design question is whether an edited input is ever run — answer no for now, and say it in the dialog |
| 2 | Parallel local runs | 5, S | 5, **S for CASTEP, S–M for ORCA, M for QE** | `castep.py:250` already reads `settings.cores`. Ship CASTEP OpenMP first; it is a field-enable and one word in `job.py:221` |
| 3 | Vibrational mode animation | 5, S–M | 5, **S–M for CASTEP and ORCA, M for QE** | QE has no eigenvector source in the present pipeline. `Mode` (`results.py:54`) needs a `vectors` field first, and the mode must be keyed by the engine's number, not by row index, or the wrong mode animates |
| 4 | Export of curves, structures and images | 5, S | 5, **S for one format each, M for the bundle** | Add: the geometry exported must be the run's, not the current sample's — they differ as soon as an optimisation is applied (`py_backend.py:213`) |
| 5 | Force-field clean-up and a fast xTB engine | 5, M | **4, M** | Attractiveness down: clean-up without bonds-with-orders is a force field on a wrong topology. It depends on §6's third consequence, so it is not the cheap win the list implies. xTB through ORCA is days; xTB as an adapter is weeks |
| 6 | Import by SMILES, name or database | 4, S–M | 4, **M** | Every path is a network path or an RDKit path, and both need the licence decision of §5.3 above |
| 7 | Orbital and density isosurfaces | 5, L | 5, **L** | Confirmed, and the GPT review's warning about the three different kinds of grid is the important part. Note that only CASTEP has a folder-aware reader today, so "results must take files from the run folder" is a prerequisite, not a detail |
| 8 | Job history | 5, M–L | **5, M for records, M–L for comparison** | Split as the GPT review says. But records come first and they are small: one JSON per run folder plus a reader |
| 9 | Draw tool with fragments | 5, L | 5, **L** | Confirmed. Element choice, element replacement, copy/paste and undo should ship a year before this and will teach you whether the demand is real |
| 10 | Relaxed scans, transition states and NEB | 4, M | 4, **M for one ORCA scan, M–L for TS/IRC, L+ for the set** | Confirmed. A 2D scan is a different product from a 1D scan |

## 7. Is the list sufficient?

As an inventory: yes. 83 rows, correctly grouped, no invented products, no invented features,
and the "seen in" column is honest about where each idea comes from.

As a plan: no, for four reasons that are all fixable without new research.

1. **It is organised by feature, not by task.** Nothing in it says what a user does in their
   first session. Two task statements — "molecule: build, clean, optimise, inspect modes,
   export" and "crystal: verify pseudopotentials, converge cut-offs and k-mesh, compare energy
   per atom, run bands" — would rank the 83 rows better than the attractiveness column does.
2. **It has no reliability layer.** Persistence, provenance, re-open, staleness and partial
   results are not features in the list's sense; they are the substrate every feature in §4.4
   and §4.5 stands on. The GPT review's step 1 is right to put them first.
3. **Its effort scale is unanchored.** Every S in the list is a guess. Give one worked example
   per size class from this code base and the column becomes usable.
4. **Its evidence for demand is the competition's feature list.** That is a reasonable start
   and it is not a measurement. One afternoon with three colleagues and a stopwatch on the
   current build would settle more of the ordering than another survey of Materials Studio.

### What I would add to the list itself

| Feature | Seen in | Attr. | Diff. | Note |
|---|---|---|---|---|
| Command palette over all actions | Qu | 4 | S | Cheapest navigation win available; nothing in the code base prevents it |
| Per-run `results.json` and a run record | — (needs it) | 5 | S | Not a competitor feature; the precondition for history, comparison and import |
| Copy, paste and duplicate atoms | Qu, Av, MS | 4 | S | The list's draw tool needs it; it is useful on its own |
| Clash and close-contact check | Qu, Av | 3 | S | Better as a validity warning before a job than as a display after one |
| Atomic masses, and a "Save structure as…" | all | 4 | S | Masses unblock thermochemistry, isotopes and mass-weighted animation; Save is the one export every package has and EasyQM lacks |

## 8. Answers to the list's §7 open questions

* **Molecule or crystal first?** Crystal, for this branch. CASTEP already carries the parallel
  path, the folder-aware reader, the frame history and the mode numbers; the molecule side needs
  bonds-with-orders before any builder feature pays off.
* **Should a hand-edited input be run as edited?** Not in the first release. Preview read-only,
  Save to disk, and the dialog says the edit is not tracked. Avogadro allows it and pays for it
  with the ambiguity the list itself names.
* **Is RDKit acceptable?** Yes, as an optional extra, and answer it before §4.1 is planned —
  the alternative is a GPL dependency that cannot be imported in-process in a BSD-3 project.
* **What is Qurcuma?** Resolved. Conrad Hübler's GPL-3.0 Qt front end to Curcuma; the feature
  list in §2 needs correcting upward, and the assistant-exclusivity claim must go.

## 9. Verification scope

Ran the full suite (`432 passed`, 43 s) and the nine modules the GPT review names (`283
passed`), in `C:\Anaconda3\envs\ai`. Read the adapters, the runner, the job, the results and
project logic, the assistant's tool table, the Sample page QML, the Summary page QML and the
viewer. Executed three targeted checks: the silicon fixture read twice, a synthetic ORCA
completion log, and a synthetic QE completion log. Fetched the Qurcuma repository README;
the Avogadro page cited by the GPT review returned 404 and that claim is left unverified. I did
not run the six competing GUIs, did not run a production calculation and did not time anything.
