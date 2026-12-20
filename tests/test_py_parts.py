# SPDX-FileCopyrightText: 2026 EasyQM contributors
# SPDX-License-Identifier: BSD-3-Clause
"""Proxies of the Sample, Calculations and Method parts, and their relays in PyBackend."""

import json
import math
import re
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtCore import QUrl

from Backends.Py.calculations import Calculations
from Backends.Py.job import Job
from Backends.Py.logic.calculations import CalculationType
from Backends.Py.logic.engines.base import EngineInfo
from Backends.Py.logic.engines.orca import OrcaAdapter
from Backends.Py.logic.method import Method as MethodLogic
from Backends.Py.logic.method import RunSettings
from Backends.Py.logic.project import Project as ProjectLogic
from Backends.Py.logic.results import BandStructure
from Backends.Py.logic.results import DensityOfStates
from Backends.Py.logic.results import Excitation
from Backends.Py.logic.results import ExcitedStates
from Backends.Py.logic.results import Results as ResultsLogic
from Backends.Py.logic.runner import JobState
from Backends.Py.logic.sample import Cell
from Backends.Py.method import Method
from Backends.Py.py_backend import PyBackend
from Backends.Py.results import Results
from Backends.Py.sample import Sample
from fakes import FakeAdapter
from fakes import FakeCrystalAdapter
from fakes import FakeSecondCrystalAdapter
from fakes import ScriptAdapter
from fakes import emissions as _emissions


def _settings(tmp_path) -> QSettings:
    return QSettings(str(tmp_path / 'settings.ini'), QSettings.Format.IniFormat)


# Sample


def test_sample_starts_with_benzene(qcore_application):
    sample = Sample()
    assert sample.formula == 'C6H6'
    assert sample.summary == 'benzene.xyz · C6H6 · 12 atoms'
    assert len(sample.atoms) == 12
    assert sample.atoms[1] == {  # fractional 0 for a molecule
        'label': 'C2',
        'element': 'C',
        'x': 1.2051,
        'y': 0.6958,
        'z': 0.0,
        'fx': 0.0,
        'fy': 0.0,
        'fz': 0.0,
        'fixed': False,
    }
    assert len(sample.sceneBonds) == 12 and sample.sceneBonds[0] == [0, 1]


def test_sample_point_group_is_found_once_per_change(qcore_application, nacl_cif, monkeypatch):
    calls = []
    found = sys.modules['Backends.Py.sample'].point_group
    monkeypatch.setattr('Backends.Py.sample.point_group', lambda atoms: calls.append(1) or found(atoms))
    sample = Sample()

    assert sample.pointGroup == sample.pointGroup == 'D6h' and len(calls) == 1
    changes = _emissions(sample.sampleChanged)
    sample.setAtomCoordinate(0, 2, '0.3')  # C1 out of the ring plane
    assert changes and sample.pointGroup == 'Cs' and len(calls) == 2

    sample.loadStructure(str(nacl_cif))
    assert sample.pointGroup == '' and len(calls) == 2  # a crystal has a space group instead


def test_sample_fix_flag(qcore_application):
    sample = Sample()
    changes = _emissions(sample.atomsChanged)

    sample.setAtomFixed(3, True)
    sample.setAtomFixed(3, True)

    assert len(changes) == 1
    assert sample.atoms[3]['fixed'] and sample.fixedCount == 1


def test_sample_fix_applies_to_the_selection(qcore_application):
    sample = Sample()
    sample.selectAtom(0, 'only')
    sample.selectAtom(2, 'range')
    changes = _emissions(sample.atomsChanged)

    sample.setAtomFixed(1, True)  # a selected row: all three
    assert [atom['fixed'] for atom in sample.atoms[:4]] == [True, True, True, False]

    sample.setAtomFixed(3, True)  # an unselected row: that one only
    sample.setAtomFixed(0, False)
    assert [atom['fixed'] for atom in sample.atoms[:4]] == [False, False, False, True]
    assert len(changes) == 3


def test_sample_selection(qcore_application):
    sample = Sample()
    changes = _emissions(sample.selectionChanged)

    sample.selectAtom(0, 'only')
    sample.selectAtom(0, 'only')  # unchanged, no signal
    sample.selectAtom(6, 'toggle')
    assert sample.selectedAtoms == [0, 6] and sample.selectionText == 'C1, H7'

    sample.selectAtom(0, 'toggle')  # taken out
    assert sample.selectedAtoms == [6]

    sample.selectAtom(2, 'only')  # replaces
    assert sample.selectedAtoms == [2]

    sample.clearSelection()
    sample.clearSelection()
    assert sample.selectedAtoms == [] and sample.selectionText == ''
    assert len(changes) == 5


def test_sample_selection_measurement(qcore_application):
    sample = Sample()
    measurements = []
    for picks in ([0], [0, 1], [0, 1, 2], [6, 0, 1, 7], [0, 1, 2, 3], [6, 0, 5, 11], [0, 1, 2, 3, 4]):
        sample.clearSelection()
        for index in picks:
            sample.selectAtom(index, 'toggle')
        measurements.append(sample.selectionMeasurement)

    assert measurements == [
        '',
        'distance = 1.3915\u00a0Å',  # C1-C2
        'angle = 120.00°',  # C1-C2-C3, at C2
        'dihedral = 0.00°',  # H7-C1-C2-H8, cis in the ring plane
        'dihedral = 0.00°',
        'dihedral = 0.00°',
        '',  # five atoms
    ]

    sample.clearSelection()
    for index in (0, 1, 0):  # C1 picked twice is taken out again: C2 only
        sample.selectAtom(index, 'toggle')
    assert sample.selectionMeasurement == ''


def test_sample_measurement_sign_and_undefined(qcore_application, tmp_path):
    xyz = tmp_path / 'four.xyz'
    xyz.write_text('5\n\nC 1 0 0\nC 0 0 0\nC 0 0 1\nC 0 -1 1\nC 0 0 -1\n', encoding='utf-8')
    sample = Sample()
    sample.loadStructure(str(xyz))

    sample.selectAtom(0, 'only')
    sample.selectAtom(3, 'range')
    assert sample.selectionMeasurement == 'dihedral = \u221290.00°'

    sample.selectAtom(4, 'only')  # 5, 2, 3, 4 with 2 and 3 on a line with 5
    for index in (1, 2, 3):
        sample.selectAtom(index, 'toggle')
    assert sample.selectionMeasurement == 'dihedral undefined'


def test_sample_range_selection(qcore_application):
    sample = Sample()

    sample.selectAtom(3, 'range')  # no anchor yet: this atom alone
    assert sample.selectedAtoms == [3]

    sample.selectAtom(2, 'only')
    sample.selectAtom(6, 'range')
    assert sample.selectedAtoms == [2, 3, 4, 5, 6] and sample.selectionText == '5 atoms'

    sample.selectAtom(0, 'range')  # from the same anchor, the other way, replacing
    assert sample.selectedAtoms == [2, 1, 0]

    sample.selectAtom(9, 'toggle')  # Ctrl-click moves the anchor
    sample.selectAtom(11, 'range')
    assert sample.selectedAtoms == [9, 10, 11]

    sample.clearSelection()  # and clearing forgets it
    sample.selectAtom(4, 'range')
    assert sample.selectedAtoms == [4]


def test_sample_loads_xyz_and_clears_the_selection(qcore_application, tmp_path):
    water = tmp_path / 'water.xyz'
    water.write_text('3\nwater\nO 0 0 0.117\nH 0 0.757 -0.468\nH 0 -0.757 -0.468\n', encoding='utf-8')
    sample = Sample()
    sample.selectAtom(11, 'only')
    changes = [_emissions(signal) for signal in (sample.sampleChanged, sample.atomsChanged, sample.selectionChanged)]
    external = _emissions(sample.externalSampleChanged)

    sample.loadStructure(QUrl.fromLocalFile(str(water)).toString())  # as the file dialog hands it over

    assert sample.summary == 'water.xyz · H2O · 3 atoms'
    assert sample.sceneBonds == [[0, 1], [0, 2]]
    assert sample.selectedAtoms == []
    assert [len(calls) for calls in changes] == [1, 1, 1] and len(external) == 1


def test_sample_load_error_keeps_the_structure(qcore_application, tmp_path):
    sample = Sample()
    sample.selectAtom(1, 'only')
    errors = _emissions(sample.loadError)

    sample.loadStructure(str(tmp_path / 'missing.xyz'))
    (tmp_path / 'bad.xyz').write_text('1\n\nQ 0 0 0\n', encoding='utf-8')
    sample.loadStructure(str(tmp_path / 'bad.xyz'))

    assert sample.formula == 'C6H6' and sample.selectedAtoms == [1]
    assert 'missing.xyz" could not be read' in errors[0][0] and 'No such file' in errors[0][0]
    assert errors[1][0].endswith('Atom 1: "Q" is not an element.')


def test_sample_loads_a_crystal(qcore_application, nacl_cif):
    sample = Sample()
    sample.selectAtom(0, 'only')
    sample.setViewRepeat(2, 1, 1)
    loads = _emissions(sample.sampleChanged)

    sample.loadStructure(str(nacl_cif))

    assert loads and sample.periodic and sample.summary == 'NaCl.cif · ClNa · Z = 4 · 8 atoms · Fm-3m'
    assert sample.cell == {
        'a': 5.6402, 'b': 5.6402, 'c': 5.6402, 'alpha': 90.0, 'beta': 90.0, 'gamma': 90.0, 'volume': 179.4252,
        'spaceGroup': 'Fm-3m', 'spaceGroupNumber': 225, 'fileSpaceGroup': 'Fm-3m',
        'vectors': [[5.6402, 0.0, 0.0], [0.0, 5.6402, 0.0], [0.0, 0.0, 5.6402]],
    }  # fmt: skip
    assert sample.spaceGroupWarning == ''
    assert sample.atoms[5]['label'] == 'Cl6' and (sample.atoms[5]['fx'], sample.atoms[5]['fy']) == (0.5, 0.0)
    assert sample.coordinates == 'fractional' and sample.viewRepeat == [1, 1, 1]
    assert sample.selectedAtoms == [] and len(sample.sceneAtoms) == 27 and len(sample.cellEdges) == 12

    oxygen = nacl_cif.with_name('oxygen.xyz')
    oxygen.write_text('1\n\nO 0 0 0\n', encoding='utf-8')
    sample.loadStructure(str(oxygen))
    assert not sample.periodic and sample.cell == {} and sample.coordinates == 'cartesian'


def test_sample_scene_is_built_once_per_change(qcore_application, nacl_cif, monkeypatch):
    import Backends.Py.sample as sample_module

    builds = []
    build = sample_module.build_scene
    monkeypatch.setattr(sample_module, 'build_scene', lambda *args: builds.append(args) or build(*args))
    sample = Sample()
    sample.loadStructure(str(nacl_cif))
    scene_changes = _emissions(sample.sceneChanged)

    for _ in range(2):
        sample.sceneAtoms, sample.sceneBonds, sample.cellEdges, sample.sceneCentre, sample.sceneExtent
    sample.setAtomFixed(0, True)  # drawn, so the scene changes, but its geometry does not
    sample.selectAtom(1, 'only')
    assert sample.sceneAtoms[0]['fixed'] and sample.selectedSceneAtoms
    assert len(builds) == 1 and len(scene_changes) == 1

    sample.setViewBoundaryAtoms(False)
    assert len(sample.sceneAtoms) == 8 and len(builds) == 2 and len(scene_changes) == 2


def test_sample_repeat_is_clamped_and_limited(qcore_application, nacl_cif, tmp_path):
    sample = Sample()
    sample.loadStructure(str(nacl_cif))
    sample.setViewRepeat(0, 9, 2)
    assert sample.viewRepeat == [1, 4, 2]

    big = tmp_path / 'big.xyz'  # 40 atoms: 4 × 4 × 3 cells are 1920, 4 × 4 × 4 are 2560
    big.write_text('40\nLattice="10 0 0 0 10 0 0 0 10"\n' + ''.join(f'Ar {i % 10} {i // 10} 0\n' for i in range(40)))
    sample.loadStructure(str(big))
    sample.setViewRepeat(4, 4, 3)
    refusals = _emissions(sample.viewChanged)
    sample.setViewRepeat(4, 4, 4)
    assert sample.viewRepeat == [4, 4, 3] and refusals  # the controls re-read the repeat


def test_sample_selects_copies_in_other_cells(qcore_application, nacl_cif):
    sample = Sample()
    sample.loadStructure(str(nacl_cif))
    scene = sample.sceneAtoms
    home = 0  # Na1 at the origin is the first scene atom
    along_a = next(i for i, atom in enumerate(scene) if atom['atom'] == 0 and atom['x'] > 5 and atom['y'] == atom['z'] == 0)

    sample.selectSceneAtom(home, 'only')
    sample.selectSceneAtom(along_a, 'toggle')

    assert sample.selectionText == 'Na1, Na1 [1 0 0]'
    assert sample.selectionMeasurement == 'distance = 5.6402\u00a0Å'  # the lattice parameter
    assert sample.selectedAtoms == [0] and sample.selectedSceneAtoms == [home, along_a]

    sample.selectAtom(0, 'only')  # a table row is the atom in its own cell
    assert sample.selectedSceneAtoms == [home] and sample.selectionText == 'Na1'

    sample.selectSceneAtom(along_a, 'toggle')
    sample.setViewBoundaryAtoms(False)  # the copy is no longer drawn but stays selected
    assert sample.selectedSceneAtoms == [0] and sample.selectionText == 'Na1, Na1 [1 0 0]'


def test_sample_edits_atom_coordinates(qcore_application):
    sample = Sample()
    sample.selectAtom(0, 'only')
    sample.selectAtom(1, 'toggle')
    changes = [_emissions(signal) for signal in (sample.atomsChanged, sample.sceneChanged, sample.selectionChanged)]
    scene = sample.sceneAtoms

    sample.setAtomCoordinate(1, 2, '−0,5')  # minus sign and decimal comma as typed

    assert sample.atoms[1]['z'] == -0.5 and sample.sceneAtoms[1]['z'] == -0.5 and scene[1]['z'] == 0.0
    assert all(len(emitted) == 1 for emitted in changes)
    assert sample.selectedAtoms == [0, 1] and sample.selectionMeasurement.startswith('distance = 1.4786')

    for text in ('', 'abc', 'nan', '-0.5'):  # not a number, or no change
        sample.setAtomCoordinate(1, 2, text)
    sample.setAtomCoordinate(99, 0, '1')
    sample.setAtomCoordinate(1, 3, '1')
    assert all(len(emitted) == 1 for emitted in changes)


def test_sample_edits_fractional_coordinates_and_the_cell(qcore_application, nacl_cif):
    sample = Sample()
    sample.loadStructure(str(nacl_cif))
    loads = _emissions(sample.structureLoaded)
    changes = _emissions(sample.sampleChanged)

    sample.setAtomCoordinate(0, 0, '1.25')  # fractional, as the tables show a crystal

    assert sample.atoms[0]['fx'] == 0.25 and sample.atoms[0]['x'] == 1.4101
    # The file's group is dropped; the atoms' is found again, lower now: one Na moved.
    assert sample.cell['fileSpaceGroup'] == '' and sample.cell['spaceGroup'] == 'P4mm'
    assert sample.summary == 'NaCl.cif · ClNa · Z = 4 · 8 atoms · P4mm' and sample.spaceGroupWarning == ''

    sample.setCoordinates('cartesian')
    sample.setAtomCoordinate(0, 0, '2.82010')
    assert sample.atoms[0]['fx'] == 0.5

    sample.setCellParameter('a', '6')
    assert sample.cell['a'] == 6.0 and sample.cell['b'] == 5.6402 and sample.atoms[0]['x'] == 3.0
    sample.setCellParameter('gamma', '100')
    assert sample.cell['gamma'] == 100.0 and sample.cell['alpha'] == 90.0
    assert len(changes) == 4 and not loads

    for name, text in (('a', '-1'), ('beta', '200'), ('gamma', 'x'), ('volume', '100'), ('a', '6')):
        sample.setCellParameter(name, text)
    assert len(changes) == 4 and sample.cell['a'] == 6.0


def test_sample_shows_a_zmatrix_for_molecules_only(qcore_application, nacl_cif):
    sample = Sample()
    assert sample.zmatrix == [] and sample.zmatrixError == ''
    changes = _emissions(sample.zmatrixChanged)

    sample.setCoordinates('zmatrix')

    rows = sample.zmatrix
    assert sample.coordinates == 'zmatrix' and changes and len(rows) == 12
    assert sorted(row['atom'] for row in rows) == list(range(12))
    assert (rows[0]['bondTo'], rows[0]['angleTo'], rows[0]['dihedralTo']) == ('', '', '')
    assert rows[1]['bondTo'] == rows[0]['label'] and rows[1]['angleTo'] == ''
    assert rows[2]['angleTo'] != '' and rows[2]['dihedralTo'] == ''
    assert all(row['dihedralTo'] for row in rows[3:])
    assert rows[1]['bond'] == pytest.approx(1.3915, abs=1e-3) and set(rows[1]) == {
        'atom', 'label', 'element', 'bondTo', 'bond', 'angleTo', 'angle', 'dihedralTo', 'dihedral'
    }  # fmt: skip

    sample.setCoordinates('fractional')  # a molecule has none
    assert sample.coordinates == 'zmatrix'

    sample.loadStructure(str(nacl_cif))
    sample.setCoordinates('zmatrix')  # a crystal has none
    assert sample.coordinates == 'fractional' and sample.zmatrix == []


def test_sample_edits_the_zmatrix(qcore_application):
    from Backends.Py.logic.geometry import distance

    sample = Sample()
    sample.setCoordinates('zmatrix')
    rows = sample.zmatrix
    hydrogen = next(row for row in rows if row['element'] == 'H')
    bonded = next(i for i, atom in enumerate(sample.atoms) if atom['label'] == hydrogen['bondTo'])
    changes = [_emissions(signal) for signal in (sample.zmatrixChanged, sample.sceneChanged, sample.externalSampleChanged)]

    sample.setZmatrixValue(hydrogen['atom'], 'bond', '1,2')

    atoms = sample.logic.atoms
    assert distance(atoms[hydrogen['atom']], atoms[bonded]) == pytest.approx(1.2)
    after = sample.zmatrix
    assert [row['atom'] for row in after] == [row['atom'] for row in rows]  # same construction
    assert next(row for row in after if row['atom'] == hydrogen['atom'])['bond'] == 1.2
    assert all(len(emitted) == 1 for emitted in changes)

    for atom, field, text in (
        (hydrogen['atom'], 'bond', '1.2'),  # unchanged
        (hydrogen['atom'], 'bond', '-1'),  # out of range
        (hydrogen['atom'], 'angle', 'abc'),
        (hydrogen['atom'], 'charge', '1'),
        (rows[0]['atom'], 'bond', '2'),  # measured to the origin: not shown, not edited
        (99, 'bond', '1'),
    ):
        sample.setZmatrixValue(atom, field, text)
    assert all(len(emitted) == 1 for emitted in changes)

    sample.setCoordinates('cartesian')  # no Z-matrix edits in other coordinates
    sample.setZmatrixValue(hydrogen['atom'], 'bond', '1.0')
    assert all(len(emitted) == 1 for emitted in changes[1:])


def test_sample_range_selection_follows_the_zmatrix_rows(qcore_application):
    sample = Sample()
    sample.setCoordinates('zmatrix')
    order = [row['atom'] for row in sample.zmatrix]

    sample.selectAtom(order[2], 'only')
    sample.selectAtom(order[5], 'range')

    assert sample.selectedAtoms == order[2:6]


def test_sample_reports_a_linear_molecule_without_zmatrix(qcore_application, tmp_path):
    acetylene = tmp_path / 'acetylene.xyz'
    acetylene.write_text('4\n\nH 0 0 -1.66\nC 0 0 -0.6\nC 0 0 0.6\nH 0 0 1.66\n', encoding='utf-8')
    sample = Sample()
    sample.loadStructure(str(acetylene))

    sample.setCoordinates('zmatrix')

    assert sample.zmatrix == [] and 'linear' in sample.zmatrixError
    sample.selectAtom(0, 'only')
    sample.selectAtom(2, 'range')  # atom order when there are no rows
    assert sample.selectedAtoms == [0, 1, 2]

    sample.loadStructure(str(acetylene))  # a load starts again from Cartesian coordinates
    assert sample.coordinates == 'cartesian' and sample.zmatrixError == ''


def test_sample_edits_no_cell_of_a_molecule(qcore_application):
    sample = Sample()
    changes = _emissions(sample.sampleChanged)

    sample.setCoordinates('fractional')  # not offered for a molecule; edits stay Cartesian
    sample.setAtomCoordinate(0, 0, '0.5')
    sample.setCellParameter('a', '5')

    assert sample.atoms[0]['x'] == 0.5 and sample.cell == {} and len(changes) == 1


def test_sample_makes_a_supercell(qcore_application, nacl_cif):
    sample = Sample()
    sample.loadStructure(str(nacl_cif))
    sample.setViewRepeat(2, 2, 1)
    sample.selectAtom(3, 'only')
    loads = _emissions(sample.structureLoaded)
    changes = [_emissions(signal) for signal in (sample.sampleChanged, sample.sceneChanged, sample.externalSampleChanged)]

    sample.makeSupercell(2, 2, 2)

    assert sample.atomCount == 64 and sample.cell['a'] == 11.2804 and sample.cell['fileSpaceGroup'] == ''
    # The supercell keeps the symmetry of the atoms: spglib finds the group of the parent cell.
    assert sample.cell['spaceGroup'] == 'Fm-3m' and sample.cell['spaceGroupNumber'] == 225
    assert sample.summary == 'NaCl.cif · ClNa · Z = 32 · 64 atoms · Fm-3m'
    assert sample.viewRepeat == [1, 1, 1] and sample.selectedAtoms == []
    assert len({atom['atom'] for atom in sample.sceneAtoms}) == 64
    assert all(len(emitted) == 1 for emitted in changes) and not loads

    # One cell, counts out of range, and more atoms than the viewer draws change nothing.
    for counts in ((1, 1, 1), (0, 1, 1), (sample.supercellMax + 1, 1, 1), (4, 4, 2)):
        sample.makeSupercell(*counts)
    assert sample.atomCount == 64 and all(len(emitted) == 1 for emitted in changes)
    with pytest.raises(ValueError, match='more than 2000 atoms'):
        sample.make_supercell(4, 4, 2)

    molecule = Sample()
    changes = _emissions(molecule.sampleChanged)
    molecule.makeSupercell(2, 2, 2)
    assert molecule.atomCount == 12 and not changes


def test_sample_moves_an_atom_to_a_cartesian_position(qcore_application):
    sample = Sample()
    sample.setCoordinates('zmatrix')
    sample.selectAtom(0, 'only')
    sample.selectAtom(1, 'toggle')
    changes = [_emissions(signal) for signal in (sample.atomsChanged, sample.zmatrixChanged, sample.externalSampleChanged)]

    sample.setAtomPosition(1, 1.5, 0.5, 0.25)

    assert (sample.atoms[1]['x'], sample.atoms[1]['y'], sample.atoms[1]['z']) == (1.5, 0.5, 0.25)
    assert sample.selectedAtoms == [0, 1] and sample.selectionMeasurement.startswith('distance = ')
    assert all(len(emitted) == 1 for emitted in changes)

    sample.setAtomPosition(1, 1.5, 0.5, 0.25)  # unchanged
    sample.setAtomPosition(12, 0.0, 0.0, 0.0)
    sample.setAtomPosition(1, math.nan, 0.0, 0.0)
    assert all(len(emitted) == 1 for emitted in changes)


def test_sample_adds_an_atom_at_the_origin_and_selects_it(qcore_application, nacl_cif):
    sample = Sample()
    sample.selectAtom(0, 'only')
    changes = [_emissions(signal) for signal in (sample.atomsChanged, sample.sceneChanged, sample.externalSampleChanged)]

    sample.addAtom()

    assert sample.atomCount == 13 and sample.formula == 'C7H6' and len(sample.sceneAtoms) == 13
    new = sample.atoms[12]
    assert (new['label'], new['element'], new['x'], new['y'], new['z']) == ('C13', 'C', 0.0, 0.0, 0.0)
    assert sample.selectedAtoms == [12]
    assert all(len(emitted) == 1 for emitted in changes)

    sample.loadStructure(str(nacl_cif))
    sample.addAtom()
    new = sample.atoms[8]
    assert (new['fx'], new['fy'], new['fz']) == (0.0, 0.0, 0.0) and sample.cell['fileSpaceGroup'] == ''


def test_sample_removes_the_selected_atoms(qcore_application):
    sample = Sample()
    sample.setCoordinates('zmatrix')
    sample.removeSelectedAtoms()  # nothing selected
    assert sample.atomCount == 12

    sample.selectAtom(6, 'only')
    sample.selectAtom(0, 'toggle')
    sample.removeSelectedAtoms()

    assert sample.atomCount == 10 and sample.formula == 'C5H5' and sample.multiplicity == 2
    assert [atom['label'] for atom in sample.atoms][:6] == ['C2', 'C3', 'C4', 'C5', 'C6', 'H8']
    assert sample.selectedAtoms == [] and sample.selectionText == ''
    assert sorted(row['atom'] for row in sample.zmatrix) == list(range(10))  # new references

    for index in range(10):
        sample.selectAtom(index, 'toggle')
    sample.removeSelectedAtoms()  # all of them: refused
    assert sample.atomCount == 10 and len(sample.selectedAtoms) == 10


def test_sample_add_atom_keeps_the_scene_under_its_limit(qcore_application, tmp_path):
    crystal = tmp_path / 'crystal.xyz'
    atoms = ''.join(f'H {0.1 * n} 0 0\n' for n in range(31))
    crystal.write_text(f'31\nLattice="10 0 0 0 10 0 0 0 10"\n{atoms}', encoding='utf-8')
    sample = Sample()
    sample.loadStructure(str(crystal))
    sample.setViewRepeat(4, 4, 4)  # 31 × 64 = 1984 drawn atoms
    assert sample.viewRepeat == [4, 4, 4]

    sample.addAtom()  # 32 × 64 would be over the limit

    assert sample.viewRepeat == [1, 1, 1] and sample.atomCount == 32


# Calculations


def test_calculations_rows_and_workflow(qcore_application):
    calculations = Calculations()
    changes = _emissions(calculations.selectionChanged)
    external = _emissions(calculations.externalSelectionChanged)

    assert [row['name'] for row in calculations.rows] == [
        'Single point energy',
        'Geometry optimisation',
        'Vibrational frequencies',
        'Excited states',
        'Band structure',
        'Density of states',
    ]
    # A molecule at start-up: the crystal-only rows are greyed.
    assert all(row['enabled'] and not row['reason'] for row in calculations.rows[:4])
    assert [row['reason'] for row in calculations.rows[4:]] == ['Periodic systems only'] * 2
    assert calculations.selectedCount == 0 and calculations.workflow == []

    calculations.setSelected('single_point', True)
    calculations.setSelected('single_point', True)
    calculations.setSelected('geometry_optimisation', True)

    assert len(changes) == 2 and len(external) == 2
    assert calculations.selectedCount == 2
    assert calculations.isSelected('single_point')
    assert calculations.rows[0]['selected'] and not calculations.rows[2]['selected']
    assert [step['label'] for step in calculations.workflow] == [
        'Geometry optimisation',
        'Single point energy (at optimised geometry)',
    ]
    assert calculations.workflow[1]['step'] == 2


def test_excited_states_rows_follow_the_sample_kind(qcore_application):
    calculations = Calculations()
    calculations.setSelected('excited_states', True)
    external = _emissions(calculations.externalSelectionChanged)

    calculations.set_periodic(True)
    row = calculations.rows[3]
    assert not row['enabled'] and row['reason'] == 'Molecules only' and not row['selected']
    assert calculations.selectedCount == 0 and len(external) == 1
    calculations.setSelected('excited_states', True)  # a greyed row cannot be ticked
    assert calculations.selectedCount == 0

    calculations.set_periodic(False)
    assert calculations.rows[3]['enabled'] and not calculations.rows[3]['selected']


def test_excited_states_options(qcore_application):
    calculations = Calculations()
    changes = _emissions(calculations.excitedStatesChanged)
    calculations.setExcMethod('eom_ccsd')
    calculations.setExcStates(8)
    calculations.setExcStates(8)
    calculations.setExcTda(False)
    calculations.setExcTriplets(True)
    calculations.setExcOccupiedOrbitals(3)
    calculations.setExcVirtualOrbitals(10)
    calculations.setExcFrozenCore(False)

    assert len(changes) == 7
    options = calculations.logic.excited_states
    assert (options.method, options.states, options.tda, options.triplets) == ('eom_ccsd', 8, False, True)
    assert (options.occupied_orbitals, options.virtual_orbitals, options.frozen_core) == (3, 10, False)
    assert [choice['value'] for choice in calculations.excMethodChoices] == ['tddft', 'eom_ccsd']


def test_calculations_options(qcore_application):
    calculations = Calculations()
    opt = _emissions(calculations.optimisationChanged)
    freq = _emissions(calculations.frequenciesChanged)

    calculations.setOptMaxSteps(100)
    calculations.setOptMaxSteps(50)
    calculations.setOptConvergence('loose')
    calculations.setFreqTemperature(300.0)
    calculations.setFreqRaman(True)
    calculations.setSinglePointGeometry('input')

    assert len(opt) == 2 and len(freq) == 2
    assert calculations.optMaxSteps == 50 and calculations.optConvergence == 'loose'
    assert calculations.freqTemperature == 300.0 and calculations.freqRaman
    assert calculations.singlePointGeometry == 'input'
    assert calculations.optConvergenceChoices[2] == {'value': 'tight', 'label': 'Tight'}


def test_band_structure_and_dos_options_and_path(qcore_application, nacl_cif):
    calculations = Calculations()
    bands = _emissions(calculations.bandStructureChanged)
    dos = _emissions(calculations.densityOfStatesChanged)
    cells = _emissions(calculations.cellChanged)

    calculations.setBandsPoints(150)
    calculations.setBandsPoints(150)
    calculations.setBandsEmptyBands(4)
    calculations.setDosGridFactor(3)
    calculations.setDosEmptyBands(0)
    assert len(bands) == 2 and len(dos) == 2
    assert (calculations.bandsPoints, calculations.bandsEmptyBands) == (150, 4)
    assert (calculations.dosGridFactor, calculations.dosEmptyBands) == (3, 0)
    assert calculations.bandsPath == '' and calculations.bandsLattice == ''  # no cell yet

    crystal = Sample()
    crystal.loadStructure(str(nacl_cif))
    calculations.set_cell(crystal.logic.cell, crystal.current_space_group())
    calculations.set_cell(crystal.logic.cell, crystal.current_space_group())
    assert len(cells) == 1
    assert calculations.bandsLattice == 'Simple cubic' and calculations.bandsPath == 'Γ–X–M–Γ–R–X | M–R'
    assert 'holds 4 primitive cells (Fm-3m (225))' in calculations.bandsFoldedReason  # rock salt's cubic cell

    calculations.reset()
    assert calculations.bandsPoints == 100 and calculations.dosGridFactor == 2


# Method


def test_method_engine_detection(qcore_application):
    adapter = FakeAdapter()
    method = Method(adapters=[adapter])
    changes = _emissions(method.engineChanged)

    assert method.engineName == 'ORCA'
    assert not method.engineFound
    assert method.engineCardText.startswith('Not detected')

    adapter.info = EngineInfo(found=True, version='6.0.1', path='/opt/orca/6.0.1/orca')
    method.redetect()

    assert len(changes) == 1
    assert method.engineFound and method.engineVersion == '6.0.1'
    assert method.engineCardText == 'Version 6.0.1'


def test_method_engine_path_is_remembered(qcore_application, tmp_path):
    adapter = FakeAdapter()
    method = Method(adapters=[adapter], settings=_settings(tmp_path))
    changes = _emissions(method.engineChanged)

    executable = tmp_path / 'ORCA' / 'orca.exe'  # a file URL of this platform, as the file dialog gives
    method.setEnginePath(QUrl.fromLocalFile(str(executable)).toString())

    assert Path(adapter.executable) == executable
    assert len(changes) == 1
    assert Path(Method(adapters=[FakeAdapter()], settings=_settings(tmp_path)).adapter.executable) == executable

    method.setEnginePath('')
    assert adapter.executable is None


def test_method_settings(qcore_application):
    method = Method(adapters=[FakeAdapter()])
    theory = _emissions(method.levelOfTheoryChanged)
    scf = _emissions(method.scfChanged)
    run = _emissions(method.runSettingsChanged)

    method.setFunctional('B3LYP')
    method.setFunctional('PBE0')
    method.setBasisSet('def2-SVP')
    method.setScfMaxIterations(200)
    method.setStabilityCheck(True)
    method.setCores(4)

    assert len(theory) == 2 and len(scf) == 2 and len(run) == 1
    assert method.functional == 'PBE0' and method.basisSet == 'def2-SVP'
    assert method.scfMaxIterations == 200 and method.stabilityCheck
    assert method.cores == 4 and method.memoryGb == 16
    assert [choice['value'] for choice in method.functionalChoices][:2] == ['B3LYP', 'PBE']


def test_method_follows_the_sample_to_the_engine_that_runs_it(qcore_application, nacl_cif):
    method = Method(adapters=[FakeAdapter(), FakeCrystalAdapter()])
    engine = _emissions(method.engineChanged)
    theory = _emissions(method.levelOfTheoryChanged)
    method.setFunctional('PBE0')

    method.set_sample(Sample().logic.cell, ['C', 'H'])  # still a molecule: nothing switches
    assert method.engineName == 'ORCA' and not engine

    crystal = Sample()
    crystal.loadStructure(str(nacl_cif))
    method.set_sample(crystal.logic.cell, ['Cl', 'Na'])

    assert method.engineName == 'Quantum ESPRESSO' and method.canRun and len(engine) == 1
    assert method.functional == 'PBE' and method.basisSet == 'pw' and len(theory) == 2
    assert [choice['value'] for choice in method.functionalChoices] == ['PBE']
    assert method.auxiliaryBasisChoices == [] and not method.stabilityCheckOffered
    assert [(card['name'], card['active'], card['problem']) for card in method.engines] == [
        ('ORCA', False, 'ORCA runs molecules only; this sample is periodic.'),
        ('Quantum ESPRESSO', True, ''),
    ]
    assert method.engineExecutableFilter == 'Quantum ESPRESSO executable (pw.x pw.exe pw)'

    method.set_sample(None, [])  # each engine kept its own settings
    assert method.engineName == 'ORCA' and method.functional == 'PBE0' and method.stabilityCheckOffered
    assert method.engines[1]['problem'] == 'Quantum ESPRESSO runs crystals only; this sample is a molecule.'


def _engines(tmp_path, found=(), preferred=''):
    settings = _settings(tmp_path)
    if preferred:
        settings.setValue('engines/preferred/crystal', preferred)
    adapters = [FakeAdapter(), FakeCrystalAdapter(), FakeSecondCrystalAdapter()]
    for adapter in adapters:
        adapter.info = EngineInfo(found=adapter.name in found)
    method = Method(adapters=adapters, settings=settings)
    method.set_sample(NACL_CELL, ['Cl', 'Na'])
    return method


NACL_CELL = Cell(((5.64, 0, 0), (0, 5.64, 0), (0, 0, 5.64)))
QE, CASTEP = 'Quantum ESPRESSO', 'CASTEP'


@pytest.mark.parametrize('found, preferred, active', [
    ((), '', QE),  # nothing found, no preference: the first that can run a crystal
    ((CASTEP,), '', CASTEP),  # the first found
    ((QE, CASTEP), '', QE),  # both found: Quantum ESPRESSO until the user clicks CASTEP
    ((QE, CASTEP), CASTEP, CASTEP),  # the preference
    ((QE,), CASTEP, QE),  # the preferred engine is gone: a found one runs
    ((), CASTEP, CASTEP),  # none found: the preferred one, so that its path can be set
    ((QE,), 'ORCA', QE),  # a preference that cannot run a crystal, or names no engine, is ignored
    ((QE,), 'NWChem', QE),
])
def test_method_chooses_the_crystal_engine(qcore_application, tmp_path, found, preferred, active):
    method = _engines(tmp_path, found, preferred)
    assert method.engineName == active
    assert [card['active'] for card in method.engines] == [card['name'] == active for card in method.engines]


def test_a_click_on_a_card_makes_its_engine_active_and_preferred(qcore_application, tmp_path):
    method = _engines(tmp_path, found=(QE, CASTEP))
    switched = {name: _emissions(getattr(method, name)) for name in (
        'engineChanged', 'levelOfTheoryChanged', 'kpointsChanged', 'engineOptionsChanged', 'frequenciesNoteChanged')}
    method.setFunctional('PBE')

    method.setEngine(CASTEP)

    assert method.engineName == CASTEP and all(switched.values())
    assert method.engineExecutableFilter == 'CASTEP executable (castep.serial castep.serial.exe castep castep.exe)'
    assert Method(adapters=[FakeAdapter(), FakeCrystalAdapter(), FakeSecondCrystalAdapter()],
                  settings=_settings(tmp_path)).engineName == 'ORCA'  # a molecule: the crystal preference does not apply
    method.setEngine('ORCA')  # cannot run a crystal
    method.setEngine('NWChem')
    assert method.engineName == CASTEP
    method.setEngine(QE)
    assert method.engineName == QE and _settings(tmp_path).value('engines/preferred/crystal') == QE
    method.set_sample(None, [])
    method.set_sample(NACL_CELL, ['Cl', 'Na'])
    assert method.engineName == QE


def test_engine_options_follow_the_engine_and_the_sample(qcore_application, tmp_path):
    calculations = Calculations()
    method = Method(adapters=[FakeAdapter(), FakeSecondCrystalAdapter()], settings=_settings(tmp_path),
                    calculations=calculations.logic)
    assert method.engineOptions == [] and method.frequenciesNote == ''  # ORCA has none
    options = _emissions(method.engineOptionsChanged)
    warnings = _emissions(method.warning)

    method.set_sample(NACL_CELL, ['Na'])
    assert [(option['name'], option['value']) for option in method.engineOptions] == [('library', 'lib'),
                                                                                       ('precision', 'fine')]
    assert method.engineOptions[0]['choices'] == [{'value': 'lib', 'label': 'Library'},
                                                  {'value': 'na-only', 'label': 'Na only'}]
    method.setEngineOption('library', 'na-only')
    method.setEngineOption('library', 'missing')  # not offered: ignored
    method.setEngineOption('size', 'large')
    assert method.engineOptions[0]['value'] == 'na-only' and method.logic.engine_options == {'library': 'na-only'}
    method.setEngineOption('precision', 'coarse')
    assert warnings == [('precision is now coarse',)] and options

    calculations.setSelected('vibrational_frequencies', True)
    assert method.frequenciesNote == 'Frequencies with na-only'

    method.set_sample(NACL_CELL, ['Cl', 'Na'])  # 'na-only' no longer offered: back to the default, and said so
    assert method.engineOptions[0]['value'] == 'lib' and 'library' not in method.logic.engine_options
    assert warnings[-1] == ('Library: the previous choice is not available for this sample, so Library is used.',)
    assert method.logic.engine_options == {'precision': 'coarse'}

    method.reset()
    assert method.logic.engine_options == {} and method.engineOptions[1]['value'] == 'fine'


def test_a_card_that_is_found_but_does_not_start_says_why(qcore_application):
    adapter = FakeAdapter()
    adapter.info = EngineInfo(found=False, path='C:/castep.exe', detail='castep.exe does not start (0xC0000135: …)')
    assert Method(adapters=[adapter]).engineCardText == 'castep.exe does not start (0xC0000135: …)'


# Job


def _job(tmp_path, script: str, selected: bool = True) -> Job:
    adapter = ScriptAdapter()
    adapter.script = script
    calculations = Calculations()
    calculations.setSelected('single_point', selected)
    job = Job(adapter, Sample().logic, calculations.logic, MethodLogic(), RunSettings())
    job.set_executable('python')
    job.set_root_folder(str(tmp_path))
    return job


def _wait_for(job: Job, application, seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while job.running:
        assert time.monotonic() < end, 'job did not end'
        application.processEvents()
        time.sleep(0.05)


def test_job_runs_and_streams_output(qcore_application, tmp_path):
    job = _job(tmp_path, 'import time\nprint("step 1", flush=True)\ntime.sleep(1)\nprint("DONE")\n')
    appended = _emissions(job.outputAppended)
    reset = _emissions(job.outputChanged)

    job.run()
    assert job.running and job.state == 'running' and job.stateLabel == 'Running'
    assert job.folder == str(tmp_path / 'runs' / '001')
    assert (tmp_path / 'runs' / '001' / 'job.inp').read_text(encoding='utf-8').startswith('import time')
    _wait_for(job, qcore_application)

    assert job.state == 'completed' and job.message.startswith('Completed in ')
    assert job.output.splitlines() == ['step 1', 'DONE']
    assert ''.join(text for (text,) in appended) == job.output
    assert len(reset) == 2  # cleared at the start, complete at the end
    assert job.outputPath == str(tmp_path / 'runs' / '001' / 'job.out')
    assert job.stepStates == {'single_point': 'completed'}


def test_job_step_states_follow_the_output(qcore_application, tmp_path):
    job = _job(
        tmp_path, 'import time\nprint("energy", flush=True)\ntime.sleep(1)\nprint("frequencies")\nraise SystemExit(3)\n'
    )
    job._adapter.step_markers = {CalculationType.VIBRATIONAL_FREQUENCIES: re.compile('frequencies')}
    job._calculations.set_selected(CalculationType.VIBRATIONAL_FREQUENCIES, True)

    job.run()
    assert job.stepStates == {'single_point': 'running', 'vibrational_frequencies': 'idle'}
    _wait_for(job, qcore_application)

    assert job.stepStates == {'single_point': 'completed', 'vibrational_frequencies': 'failed'}


def test_job_fails_on_exit_code_or_missing_success_line(qcore_application, tmp_path):
    job = _job(tmp_path, 'print("DONE")\nraise SystemExit(2)\n')
    job.run()
    _wait_for(job, qcore_application)
    assert job.state == 'failed' and 'exit code 2' in job.message

    job._adapter.script = 'print("no marker")\n'
    job.run()
    _wait_for(job, qcore_application)
    assert job.state == 'failed' and job.folder.endswith('002')


def test_job_fails_on_a_step_that_exits_with_zero_and_says_why(qcore_application, tmp_path):
    job = _job(tmp_path, 'print("SCF did not converge")\n')
    job._adapter.step_succeeded = lambda text: 'DONE' in text
    job._adapter.failure_reason = lambda output: 'the SCF did not converge'
    job.run()
    _wait_for(job, qcore_application)
    assert job.state == 'failed'
    assert re.fullmatch(r'ORCA failed in Single point energy after \d+ s: the SCF did not converge', job.message)
    assert job.stepStates == {'single_point': 'failed'}


def test_job_does_not_start_without_engine_or_calculation(qcore_application, tmp_path):
    job = _job(tmp_path, 'print("DONE")\n', selected=False)
    job.run()
    assert job.state == 'failed' and job.message == 'No calculation is selected.'

    job.set_executable('')
    job.run()
    assert job.state == 'failed' and 'not found' in job.message
    assert job.stepStates == {}  # no step ran
    assert not (tmp_path / 'runs').exists()


def test_job_stop(qcore_application, tmp_path):
    job = _job(tmp_path, 'import time\nprint("started", flush=True)\ntime.sleep(60)\n')
    job.run()
    time.sleep(0.5)

    job.stop()

    assert job.state == 'stopped' and job.message.startswith('Stopped after ')
    assert job.stepStates == {'single_point': 'stopped'}
    assert not job.running


# PyBackend relays


@pytest.fixture
def backend(qcore_application):
    return PyBackend()


def test_backend_fills_project_summary(backend):
    assert backend.project.sampleName == 'C6H6, 12 atoms'
    assert backend.project.engine == 'ORCA'
    assert backend.project.calculations == []

    backend.calculations.setSelected('vibrational_frequencies', True)
    assert backend.project.calculations == ['Vibrational frequencies']


def test_backend_relays_the_cell_to_the_method_part(backend, nacl_cif):
    backend.sample.loadStructure(str(nacl_cif))

    assert backend.project.sampleName == 'ClNa, 8 atoms'
    assert backend.method.periodic and backend.method.canRun and backend.method.cannotRunReason == ''
    assert backend.method.engineName == backend.project.engine == 'Quantum ESPRESSO'
    assert backend.job._adapter is backend.method.adapter  # the next job runs on it
    assert backend.method.kpointGrid == [2, 2, 2]

    backend.method.setKpointGrid(3, 3, 1)
    assert backend.method.kpointGrid == [3, 3, 1]
    backend.method.setKpointSpacing(0.05)  # a new spacing replaces the grid set by hand
    assert backend.method.kpointGrid == [4, 4, 4]


def test_backend_warns_of_folded_bands_for_a_conventional_cell_and_a_supercell(backend, nacl_cif):
    backend.sample.loadStructure(str(nacl_cif))
    assert 'holds 4 primitive cells (Fm-3m (225))' in backend.calculations.bandsFoldedReason

    backend.sample.makeSupercell(2, 1, 1)  # the file's group goes; the atoms keep theirs
    assert 'holds 8 primitive cells' in backend.calculations.bandsFoldedReason

    backend.sample.loadStructure(str(nacl_cif))
    backend.sample.setCellParameter('a', '5.7')  # an edit drops the file's group too
    backend.sample.setCellParameter('b', '5.7')
    backend.sample.setCellParameter('c', '5.7')
    assert backend.sample.logic.cell.space_group == ''
    assert 'holds 4 primitive cells (Fm-3m (225))' in backend.calculations.bandsFoldedReason


def test_backend_greys_excited_states_for_a_crystal(backend, nacl_cif):
    backend.calculations.setSelected('excited_states', True)
    assert backend.project.calculations == ['Excited states']

    backend.sample.loadStructure(str(nacl_cif))
    assert not backend.calculations.rows[3]['enabled'] and backend.project.calculations == []


def test_backend_relays_a_loaded_structure(backend, tmp_path):
    water = tmp_path / 'water.xyz'
    water.write_text('3\n\nO 0 0 0\nH 0 0.76 -0.47\nH 0 -0.76 -0.47\n', encoding='utf-8')

    backend.sample.loadStructure(str(water))

    assert backend.project.sampleName == 'H2O, 3 atoms'
    assert backend.job._sample is backend.sample.logic  # the next run uses the loaded structure


def test_backend_relay_is_saved_with_the_project(backend, tmp_path):
    backend.project.setLocation(str(tmp_path / 'any'))
    backend.project.create()

    backend.calculations.setSelected('single_point', True)

    data = json.loads((tmp_path / 'untitled' / 'project.json').read_text(encoding='utf-8'))
    assert data['calculations'] == ['Single point energy']
    assert data['sample_name'] == 'C6H6, 12 atoms'
    assert data['engine'] == 'ORCA'


def test_backend_relays_job_state_and_folder(backend, tmp_path):
    backend.job.set_executable('')  # as if ORCA were not found
    backend.job.run()
    assert backend.job.state == 'failed'
    assert backend.project.status == 'failed'

    backend.project.setLocation(str(tmp_path / 'any'))
    backend.project.create()
    assert backend.job._root == str(tmp_path / 'untitled')


def test_workflow_label_follows_single_point_geometry(qcore_application):
    calculations = Calculations()
    calculations.setSelected('single_point', True)
    calculations.setSelected('geometry_optimisation', True)
    changes = _emissions(calculations.workflowChanged)

    calculations.setSinglePointGeometry('input')

    assert len(changes) == 1
    assert [step['label'] for step in calculations.workflow] == [
        'Single point energy (at input geometry)',
        'Geometry optimisation',
    ]


# Results (Summary page)

WATER = Path(__file__).parent / 'data' / 'orca_water_opt_freq.out'


def _water() -> ResultsLogic:
    return OrcaAdapter().parse(WATER.read_text(encoding='utf-8'))


def test_results_of_excited_states(qcore_application):
    results = Results()
    states = [Excitation(1, 7.589, 1, 0.0185), Excitation(1, 6.930, 3, -0.0)]
    results.set_results(ResultsLogic(excited_states=ExcitedStates('TD-DFT', states)))

    assert results.available and results.hasExcitedStates and results.hasOscillatorStrengths
    assert results.excitedStatesMethod == 'TD-DFT'
    assert results.tiles[-1] == {'title': 'Lowest excitation (eV)', 'value': '6.930',
                                 'detail': 'TD-DFT · 179 nm · f = 0.0000', 'tone': ''}
    rows = results.excitations
    assert [(row['key'], row['state'], row['spin']) for row in rows] == [(0, 1, 'singlet'), (1, 1, 'triplet')]
    assert rows[1]['strengthText'] == '0.0000' and rows[1]['strength'] == 0.0  # no negative zero

    # Open-shell EOM-CCSD: energies only
    results.set_results(ResultsLogic(excited_states=ExcitedStates('EOM-CCSD', [Excitation(1, 4.29)])))
    assert not results.hasOscillatorStrengths
    assert results.excitations[0]['spin'] == '–' and results.excitations[0]['strengthText'] == '–'
    assert results.tiles[-1]['detail'] == 'EOM-CCSD · 289 nm'

    # The split partner of a degenerate open-shell ground state: no wavelength, no stick.
    results.set_results(ResultsLogic(excited_states=ExcitedStates('EOM-CCSD', [Excitation(1, 0.009), Excitation(2, 4.29)])))
    assert results.tiles[-1] == {'title': 'Lowest excitation (eV)', 'value': '0.009', 'detail': 'EOM-CCSD', 'tone': ''}
    assert results.excitations[0]['wavelengthText'] == '–' and results.excitations[0]['wavelength'] == 0.0


def test_results_offer_only_what_was_found(qcore_application):
    results = Results()
    assert not results.available and results.placeholder.startswith('No results yet')

    results.clear('HF/def2-SVP')
    assert results.placeholder.startswith('The results appear here')

    single_point = _water()
    single_point.optimisation = single_point.frequencies = None
    results.set_results(single_point)
    assert [tile['title'] for tile in results.tiles] == ['Final energy (Eh)', 'HOMO–LUMO gap (eV)', 'Dipole moment (D)']
    assert results.tiles[0] == {'title': 'Final energy (Eh)', 'value': '−76.301100', 'detail': 'HF/def2-SVP', 'tone': ''}
    assert results.tiles[2]['detail'] == 'at the input geometry'
    assert not results.hasOptimisation and not results.hasFrequencies
    assert results.geometryRows == [] and results.modes == []

    results.set_results(ResultsLogic())
    assert not results.available and results.placeholder.startswith('The output of the last job holds no results')


def test_results_of_a_crystal_show_the_band_gap_or_the_fermi_energy(qcore_application):
    results = Results()
    results.set_results(ResultsLogic(final_energy=-45.6, homo=6.2527, lumo=6.9439, crystal=True))
    assert results.tiles[1] == {
        'title': 'Band gap (eV)',
        'value': '0.69',
        'detail': 'VBM 6.25 · CBM 6.94 · on the k-point grid',
        'tone': '',
    }

    results.set_results(ResultsLogic(final_energy=-45.6, fermi_energy=-0.5, crystal=True))
    assert results.tiles[1] == {
        'title': 'Fermi energy (eV)',
        'value': '−0.50',
        'detail': 'metallic on the k-point grid',
        'tone': '',
    }


def _bands(levels, filled=(2,)) -> BandStructure:
    """Four k-points: Γ, a point on Γ–X, X, then a jump to M."""
    kpoints = [(0, 0, 0), (0, 0.25, 0), (0, 0.5, 0), (0.5, 0.5, 0)]
    return BandStructure([0.0, 0.3, 0.6, 0.6], levels, [(0.0, 'Γ'), (0.6, 'X|M')], [0, 3],
                         list(filled) if filled else None, 'Simple cubic', kpoints)


def test_results_band_structure_relative_to_the_valence_band_maximum(qcore_application):
    results = Results()
    # Two filled bands; VBM 1.0 at Γ, CBM 2.0 at X: an indirect gap.
    levels = [[[-5.0, 1.0, 3.0], [-4.0, 0.5, 2.5], [-3.0, 0.2, 2.0], [-3.0, 0.1, 2.2]]]
    dos = DensityOfStates([[[0.0, 1.0, 2.0]]], [2.0], fermi_energy=1.5, filled=[2])
    results.set_results(ResultsLogic(homo=1.0, lumo=2.0, crystal=True, band_structure=_bands(levels),
                                     density_of_states=dos))

    assert results.hasBandStructure and results.hasDensityOfStates and results.energyReference == 'VBM'
    bands = results.bandStructure
    assert bands['levels'][0][0] == [-6.0, 0.0, 2.0] and bands['starts'] == [0, 3]
    assert bands['ticks'] == [{'x': 0.0, 'label': 'Γ'}, {'x': 0.6, 'label': 'X|M'}]
    assert results.bandGapText == 'Indirect gap of 1.00 eV along the path: VBM at Γ, CBM at X.'
    assert results.tiles[0]['detail'] == 'VBM 1.00 · CBM 2.00 · on the path and k-point grids · indirect'
    # From the lowest level less a margin to the highest band's top along the path: 3.0 at Γ.
    assert results.energyWindow == {'min': pytest.approx(-6.5), 'max': pytest.approx(2.0)}

    curve = results.densityOfStates
    assert len(curve['energies']) == 600 and curve['energies'][0] == pytest.approx(-6.5)
    peak = max(range(600), key=lambda i: curve['values'][i] if curve['energies'][i] < -0.5 else 0)
    assert curve['energies'][peak] == pytest.approx(-1.0, abs=0.02)  # the level at 0 eV, 1 eV below the VBM
    assert curve['max'] == pytest.approx(2.0 / (0.1 * math.sqrt(2 * math.pi)), rel=1e-2)

    # The narrowest broadening gets energies close enough to keep its peaks.
    results.setDosBroadening(0.01)
    narrow = results.densityOfStates
    step = narrow['energies'][1] - narrow['energies'][0]
    assert len(narrow['energies']) > 600 and step <= 0.005 + 1e-12
    assert narrow['max'] == pytest.approx(2.0 / (0.01 * math.sqrt(2 * math.pi)), rel=1e-2)
    results.setDosBroadening(0.1)

    # Without a band structure, the DOS grid's highest level; no cap above.
    high = DensityOfStates([[[0.0, 1.0, 15.0]]], [2.0], filled=[2])
    results.set_results(ResultsLogic(homo=1.0, lumo=2.0, crystal=True, density_of_states=high))
    assert results.energyWindow == {'min': pytest.approx(-1.5), 'max': pytest.approx(14.0)}


def test_results_of_a_band_structure_cut_short_in_spin_down(qcore_application):
    # A stopped run: spin down printed for two of the four k-points. No gap along the path, no crash.
    results = Results()
    levels = [[[-1.0, 0.0, 2.0]] * 4, [[-1.0, 0.0, 2.0]] * 2]
    bands = _bands(levels, filled=(2, 2))
    assert bands.edges() is None
    results.set_results(ResultsLogic(homo=0.0, lumo=2.0, crystal=True, band_structure=bands))
    assert results.bandGapText == ''
    assert 'direct' not in results.tiles[0]['detail']


def test_results_direct_gap_metal_and_broadening(qcore_application):
    results = Results()
    direct = [[[-1.0, 0.0, 2.0], [-1.0, 1.0, 1.5], [-1.0, 0.0, 2.0], [-1.0, 0.0, 2.0]]]
    results.set_results(ResultsLogic(homo=1.0, lumo=1.5, crystal=True, band_structure=_bands(direct)))
    assert results.bandGapText == 'Direct gap of 0.50 eV at a point on Γ–X.'

    # The VBM is reached at Γ and at X, the CBM only at X: direct at X, not indirect from Γ.
    tied = [[[-1.0, 0.0, 2.0], [-1.0, -0.5, 2.5], [-1.0, 0.0, 1.0], [-1.0, -0.2, 3.0]]]
    results.set_results(ResultsLogic(homo=0.0, lumo=1.0, crystal=True, band_structure=_bands(tied)))
    assert results.bandGapText == 'Direct gap of 1.00 eV at X.'
    assert results.tiles[0]['detail'].endswith('· direct')

    # An even electron count with overlapping bands is a metal too; without empty bands no gap is known.
    overlapping = [[[-1.0, 1.0, 2.0], [-1.0, 2.5, 3.0], [-1.0, 0.0, 2.0], [-1.0, 0.0, 2.0]]]
    results.set_results(ResultsLogic(fermi_energy=2.2, crystal=True, band_structure=_bands(overlapping)))
    assert results.bandGapText.startswith('Metallic along the path')
    filled_only = [[[-1.0, 0.0]] * 4]
    results.set_results(ResultsLogic(homo=0.5, lumo=1.5, crystal=True, band_structure=_bands(filled_only)))
    assert results.bandGapText.startswith('No gap along the path: only the filled bands')

    metal = ResultsLogic(fermi_energy=0.3, crystal=True, band_structure=_bands(direct, filled=None))
    results.set_results(metal)
    assert results.energyReference == 'E_F' and results.bandGapText.startswith('Metallic along the path')
    assert results.tiles[0]['detail'] == 'metallic on the path and k-point grids'

    changes = _emissions(results.dosChanged)
    results.setDosBroadening(0.25)
    results.setDosBroadening(0.25)
    results.setDosBroadening(5.0)  # clamped to the largest
    assert results.dosBroadening == 1.0 and len(changes) == 2
    assert results.densityOfStates == {} and not results.hasDensityOfStates


def test_results_of_an_optimisation_with_frequencies(qcore_application):
    results = Results()
    changes = _emissions(results.resultsChanged)
    results.set_results(_water())

    assert len(changes) == 1 and results.available and results.placeholder == ''
    assert [tile['title'] for tile in results.tiles] == [
        'Final energy (Eh)',
        'Optimisation',
        'Imaginary modes',
        'HOMO–LUMO gap (eV)',
        'Dipole moment (D)',
        'Gibbs free energy (Eh)',
    ]
    optimisation, imaginary, gap = results.tiles[1], results.tiles[2], results.tiles[3]
    assert (optimisation['value'], optimisation['tone']) == ('Converged', 'good')
    assert optimisation['detail'] == '2 steps · ΔE = −0.69 kcal/⁠mol'
    assert (imaginary['value'], imaginary['tone']) == ('1', 'warning')
    assert imaginary['detail'].startswith('not a minimum · ZPE 13.2')
    assert gap['value'] == '10.34' and gap['detail'] == 'HOMO −8.71 · LUMO 1.63'
    assert results.tiles[5]['detail'] == '298.15 K, 1 atm'

    assert results.geometryRows[0] == {
        'bond': 'O1–H2',
        'bondInitial': '0.9567',
        'bondFinal': '0.9621',
        'bondChange': '+0.0054',
        'angle': 'H2–O1–H3',
        'angleFinal': '104.35',
    }
    assert results.geometryRows[1]['angle'] == '' and len(results.geometryRows) == 2
    assert results.convergenceRows[0] == {
        'criterion': 'Energy change',
        'value': '−5.00e−07',
        'tolerance': '1.0e-06',
        'met': True,
    }

    assert results.hasFrequencies and results.hasRaman
    assert results.modes[0]['imaginary'] and results.modes[0]['frequencyText'] == '−50.00'
    assert results.modes[2]['irIntensity'] == 5.0 and results.modes[2]['ramanText'] == '90.00'


def test_backend_parses_the_output_when_the_job_ends(backend):
    backend.job._set_state(JobState.RUNNING, '')
    assert not backend.results.available
    assert backend.results.placeholder.startswith('The results appear here')

    backend.job._chunks = [WATER.read_text(encoding='utf-8')]
    backend.job._set_state(JobState.COMPLETED, '')

    assert backend.results.available
    assert backend.results.tiles[0]['detail'] == 'B3LYP-D3(BJ)/def2-TZVP'
    assert backend.results.hasOptimisation and backend.results.hasFrequencies


def test_backend_starts_unedited_and_tracks_edits(backend, tmp_path):
    changes = _emissions(backend.editedChanged)
    assert not backend.edited

    backend.project.setName('Draft')  # a project never created: lost on reset
    assert backend.edited and len(changes) == 1

    backend.reset()
    backend.project.setLocation(str(tmp_path / 'Saved'))
    backend.project.setName('Saved')
    backend.project.create()
    assert not backend.edited  # on disk, and auto-saved
    backend.project.setAutoSave(False)
    backend.project.setDescription('unsaved')
    assert backend.edited
    backend.project.save()
    assert not backend.edited

    backend.method.setFunctional('PBE0')  # not in the project file: lost on reset
    assert backend.edited


def test_backend_reset_restores_the_start_up_state(backend, tmp_path, nacl_cif):
    start = {
        'functional': backend.method.functional,
        'memory': backend.method.memoryGb,
        'max_steps': backend.calculations.optMaxSteps,
    }
    job_logic = (backend.job._sample, backend.job._calculations, backend.job._settings)
    backend.project.setLocation(str(tmp_path / 'Old'))
    backend.project.setName('Old')
    backend.project.create()
    backend.sample.loadStructure(str(nacl_cif))
    backend.sample.setViewRepeat(2, 2, 2)
    backend.sample.setViewBoundaryAtoms(False)
    backend.calculations.setSelected('single_point', True)
    backend.calculations.setOptMaxSteps(7)
    backend.method.setMemoryGb(4)
    backend.job._chunks = [WATER.read_text(encoding='utf-8')]
    backend.job._set_state(JobState.COMPLETED, 'Completed in 1 s')
    assert backend.results.available and backend.edited
    loads = _emissions(backend.sample.structureLoaded)

    backend.reset()

    assert not backend.project.created and backend.project.name == ProjectLogic().name
    assert backend.project.sampleName == 'C6H6, 12 atoms' and backend.project.calculations == []
    assert backend.project.engine == 'ORCA' and backend.method.engineName == 'ORCA'
    assert backend.sample.summary == 'benzene.xyz · C6H6 · 12 atoms' and loads
    assert backend.sample.viewRepeat == [1, 1, 1] and backend.sample.viewBoundaryAtoms
    assert backend.sample.coordinates == 'cartesian' and backend.sample.selectedAtoms == []
    assert backend.calculations.selectedCount == 0 and backend.calculations.optMaxSteps == start['max_steps']
    assert backend.method.functional == start['functional'] and backend.method.memoryGb == start['memory']
    assert backend.job.state == 'idle' and backend.job.output == '' and backend.job.folder == ''
    assert not backend.results.available and backend.results.placeholder.startswith('No results yet')
    assert not backend.edited
    # The job runs on the same objects as the parts, and on the reset method.
    assert (backend.job._sample, backend.job._calculations, backend.job._settings) == job_logic
    assert backend.job._method is backend.method.logic and backend.job._root == ''
    assert (tmp_path / 'Old' / 'project.json').exists()  # nothing deleted


def test_backend_reset_is_refused_while_a_job_runs(backend):
    backend.calculations.setSelected('single_point', True)
    backend.job._set_state(JobState.RUNNING, '')

    backend.reset()

    assert backend.calculations.selectedCount == 1 and backend.job.running


def _load_water(backend, tmp_path) -> None:
    """Water at the start geometry of the optimisation in WATER."""
    water = tmp_path / 'water.xyz'
    water.write_text('3\n\nO 0 0 0.117\nH 0 0.757 -0.468\nH 0 -0.757 -0.468\n', encoding='utf-8')
    backend.sample.loadStructure(str(water))


def _positions(sample: Sample) -> list:
    return [(atom.x, atom.y, atom.z) for atom in sample.logic.atoms]


def test_backend_moves_the_sample_to_a_converged_optimisation(backend, tmp_path):
    _load_water(backend, tmp_path)
    backend.sample.setAtomFixed(0, True)
    backend.sample.selectAtom(1, 'only')
    scene = _emissions(backend.sample.sceneChanged)
    relayed = _emissions(backend.sample.externalSampleChanged)

    backend.job._chunks = [WATER.read_text(encoding='utf-8')]
    backend.job._set_state(JobState.COMPLETED, '')

    assert _positions(backend.sample) == [(0.0, 0.0, 0.12), (0.0, 0.76, -0.47), (0.0, -0.76, -0.47)]
    assert backend.sample.logic.atoms[0].fixed and backend.sample.selectedAtoms == [1]
    assert scene and len(relayed) == 1
    # The results still compare the start geometry with the final one.
    assert backend.results.geometryRows[0]['bondInitial'] == '0.9567'

    backend.job._set_state(JobState.COMPLETED, '')  # the sample has moved on: no second move
    assert len(relayed) == 1


@pytest.mark.parametrize('state', [JobState.FAILED, JobState.STOPPED])
def test_backend_keeps_the_sample_after_an_unfinished_job(backend, tmp_path, state):
    _load_water(backend, tmp_path)
    before = _positions(backend.sample)

    backend.job._chunks = [WATER.read_text(encoding='utf-8')]
    backend.job._set_state(state, '')

    assert _positions(backend.sample) == before


def test_backend_keeps_a_structure_loaded_during_the_job(backend):
    before = _positions(backend.sample)  # benzene, not the water the job optimised

    backend.job._chunks = [WATER.read_text(encoding='utf-8')]
    backend.job._set_state(JobState.COMPLETED, '')

    assert _positions(backend.sample) == before


def test_backend_takes_an_optimisation_after_edits_and_edits_after_it(backend, tmp_path):
    # Edits before the job are the start geometry the job optimises.
    _load_water(backend, tmp_path)
    backend.sample.setAtomCoordinate(0, 2, '0.117')  # unchanged: still at the job's start
    backend.job._chunks = [WATER.read_text(encoding='utf-8')]
    backend.job._set_state(JobState.COMPLETED, '')
    assert _positions(backend.sample)[0] == (0.0, 0.0, 0.12)

    # The optimised geometry is edited like any other.
    backend.sample.setAtomCoordinate(0, 2, '0.2')
    assert _positions(backend.sample)[0] == (0.0, 0.0, 0.2)
    assert backend.project.sampleName == 'H2O, 3 atoms'


def test_backend_keeps_a_structure_edited_during_the_job(backend, tmp_path):
    _load_water(backend, tmp_path)
    backend.sample.setAtomCoordinate(1, 1, '0.8')  # the GUI disables this while a job runs
    edited = _positions(backend.sample)

    backend.job._chunks = [WATER.read_text(encoding='utf-8')]
    backend.job._set_state(JobState.COMPLETED, '')

    assert _positions(backend.sample) == edited


def test_backend_relays_an_edited_cell_to_the_method_part(backend, nacl_cif):
    backend.sample.loadStructure(str(nacl_cif))
    assert backend.method.kpointGrid == [2, 2, 2]

    backend.sample.setCellParameter('c', '2.5')

    assert backend.method.kpointGrid == [2, 2, 4]


def test_backend_optimisation_updates_the_zmatrix(backend, tmp_path):
    _load_water(backend, tmp_path)
    backend.sample.setCoordinates('zmatrix')
    before = backend.sample.zmatrix
    changes = _emissions(backend.sample.zmatrixChanged)

    backend.job._chunks = [WATER.read_text(encoding='utf-8')]
    backend.job._set_state(JobState.COMPLETED, '')

    after = backend.sample.zmatrix
    assert changes and [row['atom'] for row in after] == [row['atom'] for row in before]
    assert after[1]['bond'] != before[1]['bond'] and backend.sample.coordinates == 'zmatrix'
