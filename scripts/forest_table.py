#!/usr/bin/env python3
"""
forest_table.py -- write the genre map and leaf outlines as JSON.

The Knowledge Press web forest mirrors :data:`gutenberg_kg.treegeom.GENRE_SPECIES`
and :data:`gutenberg_kg.leafshapes.LEAF_SHAPES` by hand in
``web/src/game/species.ts``.  Its parity test reads this script's output,
committed as ``web/tests/fixtures/forest_table.json``, and fails when the two
differ.  The leaf entries use the web's own form: ``{"shape": "ovate",
"width": w}`` or ``{"shape": "outline", "half": [[x, y], ...], "smooth": b}``.
The habits themselves come from kgmodule-utils' ``scripts/species_table.py``.

Usage::

    python scripts/forest_table.py > ../knowledge_press/web/tests/fixtures/forest_table.json

Author: Eric G. Suchanek, PhD
"""

from __future__ import annotations

import json
import sys

from gutenberg_kg.leafshapes import LEAF_SHAPES, LeafShape
from gutenberg_kg.treegeom import DEFAULT_SPECIES, GENRE_SPECIES


def _leaf(shape: LeafShape) -> dict:
    """
    One leaf in the web's ``LeafShape`` form.

    :param shape: The Python leaf.
    :return: A JSON-ready dict.
    """
    if shape.half is None:
        return {"shape": "ovate", "width": shape.width}
    return {
        "shape": "outline",
        "half": [[float(x), float(y)] for x, y in shape.half],
        "smooth": shape.smooth,
    }


def main() -> None:
    """Write the table to stdout."""
    table = {
        "default_species": DEFAULT_SPECIES,
        "genre_species": GENRE_SPECIES,
        "leaves": {name: _leaf(shape) for name, shape in LEAF_SHAPES.items()},
    }
    json.dump(table, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
