# Structure loading and atom selection: what was done

"Load structure from file…" on the Sample page now opens an XYZ file, and the molecule
appears in the viewer. Clicking a row in the Atoms table highlights that atom in the viewer,
and clicking an atom in the viewer highlights its row. The design is in `POC1.md`
section 6.2.1.

96 tests pass and ruff is clean. A scripted run of the real app with mouse clicks showed
every case below working, with no QML warnings.

## XYZ reader

Code: `src/EasyQM/Backends/Py/logic/sample.py` (`read_xyz`), with element data in
`src/EasyQM/Backends/Py/logic/elements.py`.

- The element column may be a symbol in any case, an atomic number, or a label such as
  `C12` or `Cl_a`. Extra columns (extended XYZ) and further frames (trajectories) are
  ignored.
- A bad file shows an error dialog naming the problem, and the current structure stays.
- XYZ carries no charge or spin, so loading sets charge 0 and multiplicity 1, or 2 for an
  odd electron count. The SCF reference is not switched from RKS to UKS, so a radical needs
  UKS chosen on the Method page or ORCA will fail.
- Bonds use covalent radii for elements up to Cm. Before, only nine elements had radii, so
  a bond such as C–Br could be misjudged. The viewer has standard colours for elements up
  to Rn.

## Atom selection

The selection lives in the Sample backend part rather than in the viewer. The viewer and
the table read the same selection, and later features such as "fix selected" or measuring
can use it.

| Where | Action | Effect |
|---|---|---|
| Atoms table | click a row | select only that atom |
| | Ctrl-click a row | add the atom, or take it out if already selected |
| | Shift-click a row | select the rows from the last plain or Ctrl-clicked row to this one |
| | tick *Fix* on a selected row | fix or free every selected atom (an unselected row: that atom only) |
| Viewer, select mode on | click an atom | as a row click |
| | Ctrl- or Shift-click an atom | as a row Ctrl-click (no range: atoms in space have no order) |
| | click the background | clear the selection |
| | drag | rotate; never selects |
| Toolbar | *Select atoms* | switch select mode (on by default) |
| | *Clear selection* | clear the selection |

Selected atoms get a blue ring in the viewer and a highlighted row in the table, with
"Selected: C1, C2" at the bottom left of the viewer, as in the mock-up. Picking an atom in
the viewer scrolls its row into view. The selection is not saved and is cleared when a new
file is loaded.

## Measurement

With two, three or four atoms selected, the line at the lower left of the viewer adds what
they define, in the order the atoms were picked:

- two atoms: `Selected: C1, C2 – distance = 1.5120 Å`
- three atoms: the angle at the middle atom, `– angle = 107.80°`
- four atoms: the dihedral about the middle two, `– dihedral = −59.85°`, from −180° to
  180°, positive clockwise (IUPAC)

An angle with an atom on the vertex, or a dihedral with three atoms on a line, shows
`angle undefined` or `dihedral undefined`. The calculations are in
`src/EasyQM/Backends/Py/logic/geometry.py`, shared with bond finding and the Summary
geometry table. The *Measure* toolbar button is still disabled: it is meant for labels
drawn on the structure, as in the mock-up.

## Bug fixed in the Summary tab

Clicking a row in the Summary vibrational modes table never selected the mode. EasyApp's
table delays clicks (`pressDelay: 10`) in a way that loses row clicks. The delay is now
switched off for the Atoms table and the Summary tables. The earlier check of the Summary
tab set the selected mode directly instead of clicking, which is why it slipped through.

## Other changes

- The error dialog from the Project page is now a shared component
  (`Gui/Components/MessageDialog.qml`), used by both the Project and Sample pages.
- The Load button is disabled while a job runs.

## Not done

- The loaded structure is not saved with the project or restored after a restart; the
  bundled benzene comes back. The file is not copied into the project folder either. Both
  belong with saving the rest of the sample settings.
- Other file formats would come through ASE.
