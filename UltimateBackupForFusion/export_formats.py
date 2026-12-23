# ABOUTME: Defines the ordered choices in the Fusion backup dialog.
# ABOUTME: Assigns distinct filename suffixes to the supported export formats.
from pathlib import Path
from typing import NamedTuple


class ExportFormat(NamedTuple):
    label: str
    tooltip: str
    default: bool = False
    cloud: bool = False


def _cloud_format(label, tooltip):
    return ExportFormat(f'{label} (cloud)', f'{tooltip} Requires Autodesk cloud translation.', cloud=True)


FORMATS = {
    'fusion': ExportFormat(
        'Fusion archive (F3D or F3Z)',
        'Save editable designs as F3D. Fusion packages linked assemblies online as F3Z and may email you.',
        default=True
    ),
    'step242': ExportFormat(
        'STEP (AP242) - manufacturing annotations',
        'AP242 supports 3D geometry and product manufacturing information (PMI) such as dimensions and tolerances.',
        default=True
    ),
    'step': ExportFormat(
        'STEP (AP214) - CAD exchange',
        'AP214 exchanges 3D geometry, assemblies and colors between CAD systems.'
    ),
    '3mf': ExportFormat('3MF', 'Save a mesh with units and appearance information for 3D printing.'),
    'ipt': _cloud_format('Inventor 2025 - IPT', 'Save an Inventor part or a ZIP of assembly and part files.'),
    'dwg': _cloud_format('DWG', 'Export the whole 3D design for AutoCAD.'),
    'dxf': _cloud_format('DXF', 'Export the whole 3D design for CAD interchange.'),
    'fbx': _cloud_format('FBX', 'Exchange 3D models with animation and rendering tools.'),
    'iges': ExportFormat('IGES', 'Exchange curves and surfaces with other CAD systems.'),
    'obj': ExportFormat('OBJ', 'Save a polygon mesh for modeling and rendering.'),
    'sat': ExportFormat('SAT', 'Save solid geometry in the ACIS text format.'),
    'skp': _cloud_format('SketchUp - SKP', 'Save a SketchUp model.'),
    'smt': ExportFormat('SMT', 'Save solid geometry for Autodesk Shape Manager.'),
    'stl': ExportFormat('STL', 'Save a binary triangle mesh for 3D printing.'),
    'usdz': ExportFormat('USDZ', 'Package a 3D scene for augmented reality.')
}
CLOUD_FORMATS = frozenset(name for name, option in FORMATS.items() if option.cloud)
NON_MODEL_FORMATS = {
    'original': ExportFormat('Uploaded files', 'Download the original files, including PDFs, images and ZIPs.'),
    'drawing': _cloud_format('Drawings - F3Z and PDF',
                             'Save the editable drawing with its referenced models and a PDF of all sheets.'),
    'pdf': ExportFormat('Drawing PDF', 'Save all sheets of the drawing as a PDF.'),
    'electronics': _cloud_format('Electronics projects - F3Z',
                                 'Save the project with its linked schematics and boards.'),
    'library': ExportFormat('Electronics libraries - FLBR', 'Save native Fusion electronics libraries.')
}
ALL_FORMATS = {**FORMATS, **NON_MODEL_FORMATS}


def for_file(formats, extension):
    """Route direct outputs only. Schematics and boards are checked inside their project archive."""
    choices = {
        'f3d': FORMATS,
        'f2d': ('drawing', 'pdf'),
        'fprj': ('electronics',),
        'flbr': ('library',),
        'fsch': (),
        'fbrd': ()
    }.get(extension, ('original',))
    return [name for name in formats if name in choices]


def output_suffix(format_id):
    """Return the filename ending after resolving the Fusion archive type."""
    if format_id not in ('f3d', 'f3z') and (format_id == 'fusion' or format_id not in ALL_FORMATS):
        raise ValueError(f'Unknown export format: {format_id}')
    return {
        'step242': '.AP242.step', 'step': '.AP214.step', 'iges': '.igs',
        'original': '', 'drawing': '.drawing.f3z', 'electronics': '.electronics.f3z', 'library': '.flbr'
    }.get(format_id, '.' + format_id)


def output_path(base, name, package=False):
    """Locate a published file from its inventory path and resolved export format."""
    if name == 'obj':
        return Path(base + '_OBJ') / 'mesh.obj'
    if name == 'ipt' and package:
        return Path(base + '.inventor.zip')
    return Path(base + output_suffix(name))
