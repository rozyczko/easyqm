# Other functionals for Quantum ESPRESSO

Status, 2026-11-25: option 1 (a pseudopotential library per functional) is implemented
and checked with pw.x 7.5. Options 2 (hybrids) and 3 (non-local vdW) are not started.

## 1. The question

Can the Quantum ESPRESSO engine offer functionals other than PBE, or does each one need
its own pseudopotential (PP) files?

## 2. Analysis

### How it worked before

The adapter offered PBE only and wrote no `input_dft`. pw.x took the functional from the
`functional="..."` attribute of the UPF headers, so "PBE" simply meant "whatever the SSSP
PBE library in `F:\QE\pseudo` was made with".

### What pw.x allows

`input_dft = '...'` in `&system` overrides the functional the PPs state. pw.x prints a
warning and carries on. Whether that is acceptable depends on the functional:

| Functional | New PPs needed? | Notes |
|---|---|---|
| LDA, PBEsol | Yes, for correct results | LDA or PBEsol on PBE PPs is inconsistent. The error is small but real, and lattice constants are the main reason to use PBEsol. SSSP publishes PBEsol libraries (efficiency and precision); pslibrary and PseudoDojo cover LDA and PBEsol. |
| revPBE, PW91, BLYP (other GGAs) | Ideally | The same consistency problem as above. Rarely used for crystals; not worth adding. |
| Hybrids: PBE0, HSE, B3LYP | No | PPs made with hybrids barely exist, so PBE PPs with `input_dft='hse'` is the accepted standard. The cost is elsewhere: runs are 10–100× slower, need `nqx1-3` and `ecutfock`, and ph.x does no phonons with hybrids, so Frequencies would have to be blocked. Stress (vc-relax) with USPP/PAW plus hybrids is unverified on this build; SSSP is mostly USPP/PAW. |
| vdW-DF, vdW-DF2, rVV10 | No (PBE or revPBE PPs are fine) | Built into pw.x. They could sit beside the D3 options. |
| SCAN and other meta-GGAs | n/a | The QMatSuite Windows build has no libxc, so these are unavailable. |

### Options proposed

1. **Let the PP library decide the functional.** Read the `functional` attribute from the
   UPF headers and support one subfolder per functional (`pseudo/pbe/`, `pseudo/pbesol/`),
   each with its own `cutoffs.json`. The functional list then shows only what is
   installed. This keeps the existing folder-per-library convention, and adding PBEsol
   becomes just a download.
2. **HSE and PBE0 as overrides** on the PBE library through `input_dft`, plus the EXX
   parameters. Disabled for Frequencies, with a cost warning.
3. **vdW-DF and rVV10** as dispersion choices.

Option 1 was chosen first: a modest change and the most useful one.

## 3. What was implemented (option 1)

All in [quantum_espresso.py](src/EasyQM/Backends/Py/logic/engines/quantum_espresso.py).

- **Libraries.** The UPF files directly in the pseudo folder are one library, each
  subfolder holding UPF files another, each with its own `cutoffs.json`
  (`pseudo_libraries`). The pseudo folder is found as before (`ESPRESSO_PSEUDO`,
  `~/espresso/pseudo`, or `pseudo` beside the `bin` folder of pw.x).
- **Naming.** A library is named after the functional most of its files state
  (`functional`). Both header formats are read: UPF v2 `functional="…"` and the UPF v1
  `… Exchange-Correlation functional` line. pw.x's spellings map to one name each
  (`PBE` / `SLA PW PBX PBC` → PBE, `PBESOL` / `SLA PW PSX PSC` → PBEsol, `PZ` /
  `SLA PZ NOGX NOGC` → LDA, plus PW91, revPBE, BLYP). An unknown functional keeps pw.x's
  name. A library whose files state none is named after its folder.
- **Duplicates.** Where two libraries share a functional, the first wins: the folder's own
  files, then subfolders by name. On this machine `pseudo_old` is ignored for that reason.
- **Method page.** `capabilities()` offers the functionals of the libraries found (PBE
  alone when none are found). The default method uses PBE if it is installed, otherwise
  the first library. Detection's detail line lists them:
  `pseudopotentials in F:\QE\pseudo (PBE, PBEsol)`.
- **Input.** The chosen functional selects its library's `pseudo_dir`, UPF files and
  cutoffs. No `input_dft` is written: pw.x takes the functional from the PPs, so the two
  always agree.
- **Errors.** A functional with no library stops the input with
  `No LDA pseudopotentials in … (found: PBE, PBEsol).` A file in the library made with a
  different functional stops it with
  `Na.pbesol.upf in … was made with PBE, not PBEsol.`

### PBEsol library installed

SSSP 1.3.0 PBEsol Efficiency, from the Materials Cloud SSSP record
(`https://archive.materialscloud.org/api/records/rcyfm-68h65/files`):

- `SSSP_1.3.0_PBEsol_efficiency.tar.gz`, MD5 `b6cad0d97c86d3b43ae416d6e5d8b771` (matches
  the archive).
- `SSSP_1.3.0_PBEsol_efficiency.json`, MD5 `84fbbbd8f67b551abaec2f8a9df86801`, used as
  `cutoffs.json` (its `cutoff_wfc` / `cutoff_rho` per element are read as before).
- Installed as `F:\QE\pseudo\pbesol\`: 103 UPF files. All 103 headers read as PBEsol, and
  the file found for each element is the one SSSP's JSON names. The PBE files in
  `F:\QE\pseudo` are unchanged.

To add another library, put its UPF files and a `cutoffs.json` in a new subfolder of the
pseudo folder and re-detect the engine.

### Checks

- pw.exe 7.5, Si SCF (`examples/CIF/Si.cif`) built by the adapter, once per functional:

  | Functional | `pseudo_dir` | pw.x reports | Final energy |
  |---|---|---|---|
  | PBE | `F:/QE/pseudo` | `Exchange-correlation= PBE` | −45.6476 Ry |
  | PBEsol | `F:/QE/pseudo/pbesol` | `Exchange-correlation= PBESOL` | −45.3204 Ry |

- Tests in [test_logic_quantum_espresso.py](tests/test_logic_quantum_espresso.py): header
  parsing in both formats, library naming and duplicates, the functional choosing the
  library, and both errors. The NaCl fixture's UPF files now state PBE. 316 tests pass;
  `ruff check` is clean.
- Not checked: the Method page in the running application.

### Known limitation

A project saved with PBEsol and opened on a machine that has only PBE does not fall back
to PBE. It fails when the input is written, with the message listing the functionals
found.

## 4. Next steps

- **Option 2, hybrids (HSE, PBE0).** `input_dft` on the PBE library, `nqx1-3` and
  `ecutfock`, Frequencies blocked, a cost warning. First check vc-relax with USPP/PAW
  plus EXX on this build.
- **Option 3, vdW-DF / vdW-DF2 / rVV10** as dispersion choices, exclusive with D3.
- Possibly read the PP file name from an SSSP 1.x JSON's `filename` entry instead of
  matching file names to elements.
