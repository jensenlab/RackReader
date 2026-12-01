"""Rack geometry. Positions are named by the lattice as scanned: ``col`` runs across the
short axis (8 positions, the letters A-H) and ``row`` along the long axis (12, the numbers 1-12)."""
from dataclasses import dataclass

MM_PER_INCH = 25.4


@dataclass(frozen=True)
class LabwareSpec:
    name: str
    n_letters: int = 8  # positions across the scanned image (A-H)
    n_numbers: int = 12  # positions down the scanned image (1-12)
    pitch_mm: float = 9.0
    # what a valid tube code looks like, by tube vendor; a read matching none is flagged as suspect
    code_patterns: tuple = (("thermo", r"\d{10}"), ("altemis", r"AL\d{8}"),
                     ("uuid", r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"))

    def pitch_px(self, dpi: float) -> float:
        return self.pitch_mm * dpi / MM_PER_INCH

    @property
    def n_wells(self) -> int:
        return self.n_letters * self.n_numbers


RACK_96 = LabwareSpec("rack96")


def well_name(letter_idx: int, number: int) -> str:
    return f"{chr(ord('A') + letter_idx)}{number}"


def name_well(i: int, j: int, spec: LabwareSpec, rotated_180: bool) -> str:
    """Name for lattice node (i across, j down).

    Normal: the box code sits in the top margin and A1 is the top-left node. With the rack loaded
    turned 180 degrees the box code is in the bottom margin and A1 is the bottom-right node.
    (Convention carried over from the original reader; confirm against a rack with known codes.)
    """
    if rotated_180:
        return well_name(spec.n_letters - 1 - i, spec.n_numbers - j)
    return well_name(i, j + 1)
