"""
treegeom.py — where a book's tree goes, with nothing drawn yet.

The PyVista-free half of the scene layer.  Corpus geometry is pure NumPy: the
schematic :class:`ForestLayout` that places a crown, the space-colonization
growth that reaches it, the foliage seasons, and the halo scatter.  None of it
needs VTK, and hoisting it out of :mod:`gutenberg_kg.scene` is what lets a
second renderer exist — :mod:`gutenberg_kg.povscene` composes the same tree as
analytic POV-Ray primitives without a plotter, an OpenGL context, or an
installed PyVista.

:mod:`gutenberg_kg.scene` re-exports every public name here, so
``from gutenberg_kg.scene import ForestLayout`` keeps working; new code should
import from whichever module matches what it needs, geometry or rendering.

Author: Eric G. Suchanek, PhD
"""

from __future__ import annotations

import calendar
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from importlib import resources
from pathlib import Path

import numpy as np
from kg_utils.viz3d import (
    CROWN_TOP,
    SPECIES,
    Habit,
    Layout3D,
    LayoutEdge,
    LayoutNode,
    Skeleton,
    crown_sections,
    envelope_width,
    fibonacci_annulus,
    fibonacci_sphere,
    grow_tree,
    hang_leaves,
    section_cluster,
    seed_from_key,
    vary_habit,
)

__author__ = "Eric G. Suchanek, PhD"

# ---------------------------------------------------------------------------
# Shared appearance constants
# ---------------------------------------------------------------------------

# Node colours — tree metaphor
KIND_COLOR: dict[str, str] = {
    "document": "#8B4513",  # saddle brown  — trunk root marker
    "section": "#2E8B57",  # sea green     — branch
    "chunk": "#90EE90",  # light green   — leaf
    "entity": "#FFD700",  # gold          — spore
    "topic": "#4169E1",  # royal blue    — pollen cloud
    "keyword": "#A0A0A0",  # gray          — background noise
}

# Node sizes (sphere radius in scene units)
KIND_SIZE: dict[str, float] = {
    "document": 1.8,
    "section": 0.9,
    "chunk": 0.28,
    "entity": 0.18,
    "topic": 0.22,
    "keyword": 0.12,
}

# Trunk colour (visual cylinder, not a node mesh)
TRUNK_COLOR = "#8B4513"  # saddle brown
BRANCH_COLOR = "#556B2F"  # dark olive green

# 10-color genre palette — dark-bg friendly, colour-blind safe
GENRE_PALETTE: list[str] = [
    "#E74C3C",  # crimson
    "#3498DB",  # azure
    "#2ECC71",  # emerald
    "#F39C12",  # amber
    "#9B59B6",  # purple
    "#1ABC9C",  # teal
    "#E67E22",  # orange
    "#E91E63",  # rose
    "#00BCD4",  # cyan
    "#CDDC39",  # lime
]

# Edge colours
REL_COLOR: dict[str, str] = {
    "CONTAINS": "#555555",
    "NEXT": "#3498DB",
    "SIMILAR_TO": "#E74C3C",
    "CO_OCCURS_WITH": "#9B59B6",
}

# Background gradient — night forest sky
SKY_BOTTOM = "#1a1a2e"
SKY_TOP = "#16213e"
GROUND_COLOR = "#2d4a1e"

# LOD thresholds (total visible nodes)
LOD_HIGH: int = 3000
LOD_LOW: int = 8000

# Cap on rendered edges per relation
MAX_EDGES: int = 4000


# ---------------------------------------------------------------------------
# Crown orientation helpers
#
# ``leaf_facing`` and ``oriented_cluster`` used to live here, duplicated
# verbatim in ``pycode_kg/scene3d.py``.  They are pure geometry with no book
# knowledge, so they belong in the engine; kgmodule-utils now owns them and
# both consumers import the one copy.  The promotion also fixed a latent crash
# in the version this module carried — see the note on ``oriented_cluster``
# below.
# ---------------------------------------------------------------------------


#: Genre → tree species (a key of :data:`kg_utils.viz3d.SPECIES`).  The
#: Knowledge Press web forest (``web/src/game/species.ts``) maps genres the
#: same way; its parity test reads ``scripts/forest_table.py``'s output and
#: fails when the two tables differ.
GENRE_SPECIES: dict[str, str] = {
    "philosophy": "oak",
    "english-literature": "chestnut",
    "american-literature": "maple",
    "biography": "chestnut",
    "science-fiction": "ginkgo",
    "natural-history": "larch",
    "french-literature": "plane",
    "world-literature": "plane",
    "spanish": "fig",
    "curiosities": "plane",
    "horror": "copperbeech",
    "german-literature": "beech",
    "ancient-classical": "fig",
    "sacred-texts": "plane",
    "russian-literature": "birch",
    "letters": "birch",
    "diaries": "birch",
    "shakespeare": "willow",
    "drama": "willow",
    "poetry": "willow",
    "travel": "poplar",
    "audel-electric": "poplar",
}

#: Species for a genre the table does not name.
DEFAULT_SPECIES: str = "chestnut"


def species_for(genre: str) -> str:
    """
    The tree species a genre grows.

    :param genre: Genre name.
    :return: A key of :data:`kg_utils.viz3d.SPECIES`.
    """
    return GENRE_SPECIES.get(genre, DEFAULT_SPECIES)


#: Circumference one bark texture tile covers, in scene units.  The web
#: forest's 0.9 m at its 1.7 / 4 world scale, so the bark reads the same size.
BARK_TILE: float = 0.9 * 4.0 / 1.7


#: The web forest's leaf size (``emitLeaves``' 0.22 m, at its 1.7 / 4 world
#: scale) over the default ``leaf_size`` of 0.32, so species leaves come out
#: the web's size and ``leaf_size`` still scales them.
WEB_LEAF_RATIO: float = 0.22 * 4.0 / 1.7 / 0.32

#: Half a species leaf's length, stalk to tip, over its size: the web's 1.78.
LEAF_HALF_LENGTH: float = 1.78


def species_leaf_frames(
    positions: np.ndarray,
    skeleton: Skeleton,
    *,
    size: float,
    tint: np.ndarray | None = None,
    n_tints: int = 1,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Where each species leaf goes and how it lies, as the web forest draws it.

    Placement is :func:`kg_utils.viz3d.hang_leaves`: stalk on the nearest
    twig, blade out and lifted, face to the sky.  Size follows the web's
    ``emitLeaves``: half a leaf's length is ``1.78 * r * jitter``, with *r*
    the web's leaf size and ``jitter`` from ``0.78`` to ``1.28`` by tint.
    A species outline (:mod:`gutenberg_kg.leafshapes`, stalk at ``y = -1``,
    ``x`` across) lands in world space as
    ``centre + half * (x * across + y * blade)``.

    :param positions: ``(M, 3)`` leaf positions.
    :param skeleton: Grown skeleton.
    :param size: Leaf size after density scaling (``TreeGeometry.leaf_radius``).
    :param tint: ``(M,)`` palette index per leaf, which sets the jitter;
        ``None`` for no jitter.
    :param n_tints: Palette length the tints index into.
    :return: ``(centres, half, across, blades, faces)``: ``(M, 3)`` leaf
        centres, ``(M,)`` half-lengths, and the ``(M, 3)`` unit frame.
    """
    bases, blades, faces = hang_leaves(positions, skeleton)
    jitter = (
        np.ones(len(bases))
        if tint is None
        else 0.78 + 0.5 * np.asarray(tint, dtype=float) / max(n_tints, 1)
    )
    half = size * WEB_LEAF_RATIO * LEAF_HALF_LENGTH * jitter
    centres = bases + blades * half[:, None]
    return centres, half, np.cross(blades, faces), blades, faces


def bark_texture_path(species: str) -> Path | None:
    """
    The species' bark colour map, shipped in ``gutenberg_kg/assets/bark/``.

    CC0 textures from ambientCG, the same files the Knowledge Press web
    forest uses; see that directory's ``CREDITS.md``.

    :param species: A key of :data:`kg_utils.viz3d.SPECIES`.
    :return: The image path, or ``None`` if the species has no bark image.
    """
    path = resources.files("gutenberg_kg") / "assets" / "bark" / f"{species}_color.jpg"
    return Path(str(path)) if path.is_file() else None


def book_habit(slug: str, genre: str) -> Habit:
    """
    One book's growth habit: its genre's species, nudged per book so a grove
    is not a row of clones.  Deterministic in *slug*.

    :param slug: Book slug.
    :param genre: Genre name.
    :return: The varied :class:`~kg_utils.viz3d.Habit`.
    """
    return vary_habit(SPECIES[species_for(genre)], slug)


def _nearest_neighbour_gap(points: np.ndarray) -> np.ndarray:
    """
    Distance from each point to its closest neighbour in the set.

    Used to size foliage clusters to the room a limb actually has, rather than
    to a fixed fraction of the crown.

    :param points: ``(N, 3)`` positions.
    :return: ``(N,)`` nearest-neighbour distances; all ones for a single point.
    """
    pts = np.atleast_2d(np.asarray(points, dtype=float))
    if pts.shape[0] < 2:
        return np.ones(pts.shape[0])
    dist = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=2)
    np.fill_diagonal(dist, np.inf)
    return dist.min(axis=1)


#: Fraction of a diary limb left bare next to the trunk, so the first entries
#: of a year hang on wood rather than inside the bole.
_LIMB_BARE = 0.2

#: How much further a diary's period limbs reach than a book's section tips.
_DIARY_LIMB_REACH = 1.5

#: Shortest a diary limb may be, as a fraction of the widest crown limb.  The
#: crown envelope narrows to 0.2 at the bottom and top, which squeezed Pepys's
#: 936 entries for 1660 into a sleeve around the trunk.
_DIARY_LIMB_FLOOR = 0.6

#: Bounds on a limb's length relative to its share of entries, so one sparse or
#: prolific year cannot vanish into the trunk or overrun the crown.
_DIARY_SHARE_BOUNDS = (0.5, 1.4)

#: How far into a diary's crown its trunk rises plumb: all the way.
_DIARY_LEADER = 1.0

#: Turn per year of a diary's spiral: half the golden angle, about 68.75°.
#: Consecutive years stay neighbours, so the timeline reads as a spiral
#: climbing the trunk; the golden angle a book's sections use puts them on
#: nearly opposite sides.  An irrational fraction of a turn also means no year
#: sits directly above another, which a fifth of a turn did: every fifth year
#: stacked, and from above the tree was a five-pointed star.
_DIARY_TURN = np.pi * (3.0 - np.sqrt(5.0)) / 2.0

#: Golden angle in radians; spaces entries around their limb without rows.
_GOLDEN_ANGLE = np.pi * (3.0 - np.sqrt(5.0))


def _size_limbs_by_entries(
    tips: np.ndarray, counts: list[int], base: tuple[float, float]
) -> np.ndarray:
    """
    Lengthen or shorten diary limbs by how many entries each one carries.

    The crown envelope still tapers the tree, but only down to
    :data:`_DIARY_LIMB_FLOOR` of the widest limb; the length is then scaled by
    the square root of the limb's share of entries, within
    :data:`_DIARY_SHARE_BOUNDS`.  Height and direction are unchanged.

    :param tips: ``(N, 3)`` limb tips from :func:`crown_sections`.
    :param counts: Entries on each limb, in the same order.
    :param base: Trunk base ``(x, y)``.
    :return: ``(N, 3)`` resized tips.
    """
    tips = np.array(tips, dtype=float)
    if not len(tips):
        return tips
    offsets = tips[:, :2] - np.asarray(base, dtype=float)
    reach = np.linalg.norm(offsets, axis=1)
    widest = float(reach.max()) or 1.0
    taper = np.maximum(reach / widest, _DIARY_LIMB_FLOOR)
    share = np.sqrt(np.asarray(counts, dtype=float) / max(float(np.mean(counts)), 1.0))
    new_reach = widest * taper * np.clip(share, *_DIARY_SHARE_BOUNDS)
    scale = np.divide(new_reach, reach, out=np.ones_like(reach), where=reach > 0)
    tips[:, :2] = np.asarray(base, dtype=float) + offsets * scale[:, None]
    return tips


def _period_steps(labels: list[str]) -> list[int]:
    """
    Each period's step up a diary's spiral: years since the first year when the
    labels are years, else the period's index.

    :param labels: Period labels from ``ForestLayout._period_groups``.
    :return: One step per label, starting at 0.
    """
    if labels and all(label.isdigit() for label in labels):
        first = int(labels[0])
        return [int(label) - first for label in labels]
    return list(range(len(labels)))


def _diary_limb_tips(
    steps: list[int],
    trunk_height: float,
    branch_length: float,
    habit: Habit,
    base: tuple[float, float],
) -> np.ndarray:
    """
    Limb tips for a diary: height and turn both follow the calendar.

    Step *s* (years since the first year, or the part index when undated) sets
    the limb's height, spread over the same clear-bole-to-crown-top span a
    book's sections use, and its azimuth, :data:`_DIARY_TURN` per step.  A year
    the diarist skipped leaves bare trunk and a skipped turn of the spiral.
    Reach follows the species' envelope at that height, as in
    :func:`crown_sections`.

    :param steps: Non-decreasing step per limb, lowest first.
    :param trunk_height: Height of the tree.
    :param branch_length: Crown half-width before the habit's ``width``.
    :param habit: Species habit.
    :param base: Trunk base ``(x, y)``.
    :return: ``(N, 3)`` tip positions, Z-up.
    """
    s = np.asarray(steps, dtype=float)
    span = float(s[-1] - s[0]) if len(s) else 0.0
    t = (s - s[0]) / span if span > 0 else np.full(len(s), 0.5)
    z = trunk_height * (habit.clear_bole + (CROWN_TOP - habit.clear_bole) * t)
    r = branch_length * habit.width * np.array([envelope_width(habit.envelope, x) for x in t])
    angle = (s - s[0]) * _DIARY_TURN
    return np.column_stack([base[0] + r * np.cos(angle), base[1] + r * np.sin(angle), z])


def _limb_frame(direction: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Two unit vectors perpendicular to a limb and to each other.

    :param direction: ``(3,)`` vector from the limb's base to its tip.
    :return: ``(u, v)``, spanning the plane across the limb.
    """
    d = np.asarray(direction, dtype=float)
    d = d / (np.linalg.norm(d) or 1.0)
    ref = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(d, ref)
    u /= np.linalg.norm(u)
    return u, np.cross(d, u)


def _crown_halo(
    n_points: int,
    crown: np.ndarray,
    *,
    seed: int = 0,
    inner: float = 0.75,
    outer: float = 1.45,
) -> np.ndarray:
    """
    Scatter points through a thick ellipsoidal shell around a crown.

    Entities belong to the whole book, not to any one branch, so at tree scale
    they read best drifting around the canopy — fireflies — rather than as the
    tight ball the schematic layout parks above the trunk.  The shell follows
    the crown's own proportions, so a columnar diary gets a tall halo and a
    spreading novel a broad one.

    The radial distribution is uniform *by volume* (cube-rooted), not by
    radius: a shell thin enough to place every point at nearly the same
    distance is exactly how a few thousand entities turn into an opaque egg
    around the tree.

    :param n_points: Number of positions to place.
    :param crown: ``(M, 3)`` crown points the halo should enclose.
    :param seed: RNG seed, for a reproducible scatter.
    :param inner: Inner shell radius as a multiple of the crown's half-extent;
        below 1 some spores drift down among the branches.
    :param outer: Outer shell radius, same units.
    :return: ``(n_points, 3)`` positions.
    """
    pts = np.atleast_2d(np.asarray(crown, dtype=float))
    centre = (pts.max(axis=0) + pts.min(axis=0)) / 2.0
    half = np.maximum((pts.max(axis=0) - pts.min(axis=0)) / 2.0, 1e-6)

    rng = np.random.default_rng(seed)
    unit = np.asarray(fibonacci_sphere(n_points, radius=1.0, center=np.zeros(3)), dtype=float)
    volume_uniform = rng.uniform(inner**3, outer**3, (n_points, 1)) ** (1.0 / 3.0)
    return centre + unit * half * volume_uniform


# ---------------------------------------------------------------------------
# ForestLayout — books as trees, genres as groves
# ---------------------------------------------------------------------------


class ForestLayout(Layout3D):
    """
    3-D forest layout for a multi-book corpus.

    Spatial structure
    -----------------
    - **Genres** are placed in a large Fibonacci annulus in the XY plane
      (each genre → a grove at a fixed XY centre).
    - **Books** within a genre are placed in a medium Fibonacci annulus around
      the genre centre.
    - **Per book (tree)**:
        - ``document`` node sits at the book's XY position, ``Z = 0``
          (trunk base marker).
        - ``section`` nodes are distributed on a Fibonacci upper hemisphere
          centred at the trunk apex ``(bx, by, trunk_height)``.
          Trunk height follows the web forest's power law (see *trunk_scale*).
        - ``chunk`` nodes cluster around their parent section node in a small
          Fibonacci sphere.
        - ``entity``/``topic`` nodes float in a loose cloud above the canopy
          at ``Z = trunk_height + canopy_lift``.

    :param grove_inner_radius: Inner radius for genre placement ring.
    :param grove_outer_radius: Minimum outer radius for genre ring.
    :param book_inner_radius: Inner radius for books within a genre grove.
    :param book_outer_radius: Minimum outer radius within a genre grove.
    :param trunk_scale: Layout units per meter of the web forest, whose trunks
        are ``min(6 * (n_chunks / 52) ** 0.274, 30)`` meters (``growTree.ts``
        in knowledge_press). 1.5 suits this layout's crown widths.
    :param max_trunk_height: Tallest trunk, in layout units.
    :param branch_radius: Base radius of the Fibonacci hemisphere for sections.
    :param leaf_radius: Base radius of the leaf sphere per section.
    :param canopy_lift: Z offset above trunk apex for entity / topic nodes.
    :param book_genre_map: ``{book_slug: genre}``; books not listed fall into
        the ``"unknown"`` grove.
    :param entry_times: ``{document id: ISO timestamp}`` from
        :func:`load_entry_times`, which turns an entry-structured book's limbs
        into calendar years.
    """

    def __init__(
        self,
        grove_inner_radius: float = 80.0,
        grove_outer_radius: float = 240.0,
        book_inner_radius: float = 5.0,
        book_outer_radius: float = 18.0,
        trunk_scale: float = 1.5,
        max_trunk_height: float = 45.0,
        branch_radius: float = 5.0,
        leaf_radius: float = 1.5,
        canopy_lift: float = 4.0,
        book_genre_map: dict[str, str] | None = None,
        entry_times: dict[str, str] | None = None,
    ) -> None:
        """Store layout radii/scale parameters; see class docstring for their roles."""
        self.grove_inner_radius = grove_inner_radius
        self.grove_outer_radius = grove_outer_radius
        self.book_inner_radius = book_inner_radius
        self.book_outer_radius = book_outer_radius
        self.trunk_scale = trunk_scale
        self.max_trunk_height = max_trunk_height
        self.branch_radius = branch_radius
        self.leaf_radius = leaf_radius
        self.canopy_lift = canopy_lift
        self._book_genre_map: dict[str, str] = book_genre_map or {}
        self.entry_times: dict[str, str] = entry_times or {}

        # Set during compute() so render helpers can read them
        self.trunk_positions: dict[str, np.ndarray] = {}  # doc_node_id → XYZ base
        self.trunk_heights: dict[str, float] = {}  # doc_node_id → height
        self.trunk_genres: dict[str, str] = {}  # doc_node_id → genre
        self.genre_color_map: dict[str, str] = {}  # genre → hex color
        # (trunk_axis_pt, section_tip_pt) for every section — drawn as branch lines
        self.branch_lines: list[tuple[np.ndarray, np.ndarray]] = []
        # book slug → ordered section positions, for the organic layout
        self.book_sections: dict[str, list[np.ndarray]] = {}
        # book slug → chunk positions (crown attractors for the organic layout)
        self.book_chunks: dict[str, list[np.ndarray]] = {}
        # book slug → (base XYZ, trunk height)
        self.book_trunks: dict[str, tuple[np.ndarray, float]] = {}
        # ``document`` node IDs promoted to branch stations (DiaryKG books)
        self.branch_documents: set[str] = set()
        # book slug → [(period label, entry count)] for entry-structured books
        self.book_periods: dict[str, list[tuple[str, int]]] = {}
        # book slug → growth habit its crown was placed with; grow with the same
        self.book_habits: dict[str, Habit] = {}

    def _period_groups(self, branch_nodes: list[LayoutNode]) -> list[tuple[str, list[LayoutNode]]]:
        """
        Split entry documents into the chronological periods that become limbs.

        Uses real dates when :attr:`entry_times` covers the entries — one limb
        per calendar year, which is what a reader means by "the 1665 branch".
        Without dates it falls back to equal runs of the file order, which for
        a diary is still chronological, just unlabelled.

        :param branch_nodes: Entry documents, in file order.
        :return: ``[(label, members)]`` ordered earliest first.
        """
        dated = [(self.entry_times.get(n.id), n) for n in branch_nodes]
        if all(ts for ts, _ in dated):
            by_year: dict[str, list[LayoutNode]] = defaultdict(list)
            for ts, node in dated:
                by_year[str(ts)[:4]].append(node)
            if len(by_year) >= 2:
                return sorted(by_year.items())

        n = len(branch_nodes)
        n_limbs = max(3, int(round(np.sqrt(n) / 2.0)))
        runs: dict[int, list[LayoutNode]] = defaultdict(list)
        for i, node in enumerate(branch_nodes):
            runs[min(i * n_limbs // n, n_limbs - 1)].append(node)
        return [(f"part {k + 1}", v) for k, v in sorted(runs.items())]

    def _entry_fractions(self, members: list[LayoutNode], year: bool) -> np.ndarray:
        """
        Where each entry of one period falls along its limb, from 0 to 1.

        On a calendar-year limb a dated entry sits at its fraction of the year,
        so 1 January is at the limb's base and 31 December at its tip, and a
        year the diarist abandoned in May ends partway out.  On a file-order
        part, or without usable dates, entries are spaced evenly in file order:
        a one-year diary split into parts would otherwise put every part's
        entries in the same few months of each limb.

        :param members: One period's entry documents, in file order.
        :param year: The period is a calendar year (``_period_groups``'s dated path).
        :return: ``(len(members),)`` fractions in ``[0, 1]``.
        """
        n = len(members)
        if not year:
            return (np.arange(n) + 0.5) / n
        fractions = []
        for node in members:
            ts = str(self.entry_times.get(node.id) or "")
            try:
                day = date.fromisoformat(ts[:10])
            except ValueError:
                break
            days = 366 if calendar.isleap(day.year) else 365
            fractions.append((day.timetuple().tm_yday - 0.5) / days)
        else:
            return np.asarray(fractions, dtype=float)
        return (np.arange(n) + 0.5) / n

    def compute(
        self,
        nodes: list[LayoutNode],
        edges: list[LayoutEdge],
    ) -> dict[str, np.ndarray]:
        """
        Compute 3-D positions for every node in the combined forest.

        :param nodes: All nodes across all loaded books (IDs already namespaced).
        :param edges: All edges across all loaded books.
        :return: Mapping from node ID to ``[x, y, z]`` position.
        """
        # Reset per-compute state
        self.branch_lines = []
        self.book_sections = {}
        self.book_chunks = {}
        self.book_trunks = {}
        self.branch_documents = set()
        self.book_habits = {}

        # Build containment hierarchy
        children: dict[str, list[str]] = defaultdict(list)
        for e in edges:
            if e.rel == "CONTAINS":
                children[e.src].append(e.dst)

        node_by_id = {n.id: n for n in nodes}
        positions: dict[str, np.ndarray] = {}

        # Group nodes by book slug (= first token before first ":")
        books_nodes: dict[str, list[LayoutNode]] = defaultdict(list)
        for n in nodes:
            slug = n.id.split(":")[0]
            books_nodes[slug].append(n)

        # Group books by genre; books the caller did not map fall into "unknown"
        book_genre_map = self._book_genre_map

        genres_books: dict[str, list[str]] = defaultdict(list)
        for slug in books_nodes:
            genre = book_genre_map.get(slug, "unknown")
            genres_books[genre].append(slug)

        # Place genres in a large Fibonacci annulus
        genre_list = sorted(genres_books.keys())
        n_genres = max(len(genre_list), 1)
        genre_outer = max(self.grove_outer_radius, self.grove_inner_radius + n_genres * 12.0)
        grove_centers = fibonacci_annulus(
            n_genres,
            inner_radius=self.grove_inner_radius,
            outer_radius=genre_outer,
            center=np.zeros(3),
            z_thickness=0.0,
        )
        genre_center_map: dict[str, np.ndarray] = {
            g: np.array(p) for g, p in zip(genre_list, grove_centers)
        }
        self.genre_color_map = {
            g: GENRE_PALETTE[i % len(GENRE_PALETTE)] for i, g in enumerate(genre_list)
        }

        # For each genre, place books in a medium annulus around the grove centre
        for genre, grove_center in genre_center_map.items():
            slugs = genres_books[genre]
            n_books = max(len(slugs), 1)
            book_outer = max(self.book_outer_radius, self.book_inner_radius + n_books * 3.0)
            book_positions = fibonacci_annulus(
                n_books,
                inner_radius=self.book_inner_radius,
                outer_radius=book_outer,
                center=grove_center,
                z_thickness=0.0,
            )

            for slug, book_xy in zip(slugs, book_positions):
                bx, by = float(book_xy[0]), float(book_xy[1])
                book_nodes = books_nodes[slug]
                habit = book_habit(slug, genre)
                self.book_habits[slug] = habit

                # Count chunks to determine trunk height; cap so no book dominates
                n_chunks = sum(1 for n in book_nodes if n.kind == "chunk")
                trunk_height = min(
                    self.trunk_scale * 6 * (max(1, n_chunks) / 52) ** 0.274,
                    self.max_trunk_height,
                )
                trunk_apex = np.array([bx, by, trunk_height])
                self.book_trunks[slug] = (np.array([bx, by, 0.0]), float(trunk_height))

                doc_nodes = [n for n in book_nodes if n.kind == "document"]
                section_nodes = [n for n in book_nodes if n.kind == "section"]

                # A DiaryKG graph has no sections and one ``document`` per dated
                # entry, so the entries are what branch: the book gets a single
                # synthetic trunk instead of one trunk per document stacked at
                # the same XY, and the entry documents take the branch stations.
                entry_structured = not section_nodes and len(doc_nodes) > 1
                branch_nodes = doc_nodes if entry_structured else section_nodes
                # Diary entries only: the limb point each leaf cluster faces
                # away from, and the radius that keeps it on its limb.
                entry_axis: dict[str, np.ndarray] = {}
                entry_leaf_r: dict[str, float] = {}

                if entry_structured:
                    # The trunk is the diary's timeline, so it climbs to the
                    # last period and every year forks from it.  A species'
                    # shorter leader let colonization serve the top few years
                    # from one side limb, and the crown leaned that way.
                    self.book_habits[slug] = replace(habit, leader=_DIARY_LEADER)
                    trunk_id = f"{slug}:__trunk__"
                    self.trunk_positions[trunk_id] = np.array([bx, by, 0.0])
                    self.trunk_heights[trunk_id] = trunk_height
                    self.trunk_genres[trunk_id] = genre
                    self.branch_documents.update(n.id for n in doc_nodes)
                else:
                    # Document nodes mark the trunk base
                    for doc in doc_nodes:
                        positions[doc.id] = np.array([bx, by, 0.0])
                        self.trunk_positions[doc.id] = np.array([bx, by, 0.0])
                        self.trunk_heights[doc.id] = trunk_height
                        self.trunk_genres[doc.id] = genre

                # Branch nodes — spiral up the trunk (B: real tree branching)
                n_branches = len(branch_nodes)
                branch_length = 0.0  # reused by canopy cloud below
                if n_branches and entry_structured:
                    # A diary has no chapters — just thousands of dated entries
                    # hanging off one trunk, which grows a lollipop however the
                    # crown volume is shaped.  Its real hierarchy is time, so the
                    # limbs are periods: trunk → period limb → entry cluster →
                    # chunk leaves.  Each limb is a span of the diarist's life,
                    # and because the pipe model sizes a limb by what it carries,
                    # a prolific year grows visibly heavier wood than a quiet one.
                    groups = self._period_groups(branch_nodes)
                    n_limbs = len(groups)
                    branch_length = self.branch_radius + np.sqrt(n_limbs) * 0.5
                    mean_members = n_branches / n_limbs

                    # Each limb's height and turn follow its year; the species'
                    # envelope sets its reach.  Limbs reach further than a
                    # book's section tips: the foliage runs along them instead
                    # of bulging past the tip, so the wood itself has to carry
                    # the crown's width.
                    limb_tips = _diary_limb_tips(
                        _period_steps([label for label, _ in groups]),
                        trunk_height,
                        branch_length * _DIARY_LIMB_REACH,
                        habit,
                        (bx, by),
                    )
                    limb_tips = _size_limbs_by_entries(
                        limb_tips, [len(m) for _, m in groups], (bx, by)
                    )
                    # Size clusters to the room each limb actually has.  A fixed
                    # fraction of the crown radius works for ten limbs and fails
                    # for thirty: consecutive years end up closer together than
                    # their clusters are wide, so the foliage interpenetrates and
                    # leaves take their orientation from a neighbouring limb.
                    room = _nearest_neighbour_gap(limb_tips)

                    for limb, (label, members) in enumerate(groups):
                        tip = limb_tips[limb]
                        z = float(tip[2])
                        limb_base = np.array([bx, by, z])
                        self.book_periods.setdefault(slug, []).append((label, len(members)))
                        # Within that room, a busy year still fills more of it.
                        weight = min(np.sqrt(len(members) / mean_members), 1.6)
                        cluster_r = min(0.45 * room[limb] * weight, branch_length * 0.4 * weight)
                        # Entries hang along the limb at their point in the
                        # period rather than piling onto its tip, which for
                        # Pepys meant ~365 entries per tip.  Each sits a little
                        # off the limb on the golden angle, and its leaves face
                        # away from the limb, so a year reads as a leafy branch.
                        sleeve_r = 0.5 * cluster_r
                        u, v = _limb_frame(tip - limb_base)
                        stations = _LIMB_BARE + (1.0 - _LIMB_BARE) * self._entry_fractions(
                            members, label.isdigit()
                        )
                        for i, (sec, t) in enumerate(zip(members, stations)):
                            on_limb = limb_base + t * (tip - limb_base)
                            angle = i * _GOLDEN_ANGLE
                            offset = np.cos(angle) * u + np.sin(angle) * v
                            positions[sec.id] = on_limb + sleeve_r * offset
                            entry_axis[sec.id] = on_limb
                            entry_leaf_r[sec.id] = sleeve_r
                        # The drawn limb ends at its last entry, not at the tip.
                        reach = float(stations.max()) if len(stations) else 1.0
                        self.branch_lines.append((limb_base, limb_base + reach * (tip - limb_base)))
                    self.book_sections[slug] = [positions[s.id] for s in branch_nodes]

                elif n_branches:
                    branch_length = self.branch_radius + np.sqrt(n_branches) * 0.5
                    # Sections climb the species' crown envelope on the golden
                    # angle (or in whorls), each as far out as the crown is wide.
                    tips = crown_sections(
                        n_branches, trunk_height, branch_length, habit, base=(bx, by)
                    )
                    for sec, sec_pos in zip(branch_nodes, tips):
                        z = float(sec_pos[2])
                        positions[sec.id] = sec_pos
                        # Branch line: point on trunk axis at section's Z → section tip
                        self.branch_lines.append((np.array([bx, by, z]), sec_pos))
                    self.book_sections[slug] = [positions[s.id] for s in branch_nodes]

                # Chunk nodes — upper-hemisphere cone above each branch tip
                sec_chunks: dict[str, list[str]] = {
                    n.id: children.get(n.id, []) for n in branch_nodes
                }
                book_chunk_pts: list[np.ndarray] = []
                for sec in branch_nodes:
                    _pos = positions.get(sec.id)
                    if _pos is None:
                        continue
                    sec_pos = _pos
                    chunk_ids = [
                        cid
                        for cid in sec_chunks.get(sec.id, [])
                        if node_by_id.get(cid) and node_by_id[cid].kind == "chunk"
                    ]
                    n_c = len(chunk_ids)
                    if not n_c:
                        continue
                    leaf_r = self.leaf_radius + np.sqrt(n_c) * 0.12
                    # The cluster faces the way its limb points, not straight up:
                    # a hemisphere filtered on world +Z gives every sub-canopy the
                    # same vertical dome no matter which way its branch runs, which
                    # is the giveaway that reads as wrong in parallax.  The species
                    # spreads it and lifts or hangs it.  A diary entry along a limb
                    # faces away from the limb instead, and stays within its sleeve.
                    axis = entry_axis.get(sec.id, np.array([bx, by, float(sec_pos[2])]))
                    if sec.id in entry_leaf_r:
                        leaf_r = min(leaf_r, entry_leaf_r[sec.id])
                    for cid, cpos in zip(
                        chunk_ids, section_cluster(n_c, sec_pos, axis, leaf_r, habit)
                    ):
                        positions[cid] = cpos
                        book_chunk_pts.append(cpos)

                # Chunks without a section parent (connected directly to document)
                doc_chunk_ids: list[str] = []
                for doc in doc_nodes:
                    doc_chunk_ids.extend(
                        cid
                        for cid in children.get(doc.id, [])
                        if node_by_id.get(cid)
                        and node_by_id[cid].kind == "chunk"
                        and cid not in positions
                    )
                if doc_chunk_ids:
                    raw_pts = fibonacci_sphere(
                        len(doc_chunk_ids) * 2, radius=self.leaf_radius, center=trunk_apex
                    )
                    upper_pts = [p for p in raw_pts if p[2] >= float(trunk_apex[2])]
                    if len(upper_pts) < len(doc_chunk_ids):
                        upper_pts = raw_pts[: len(doc_chunk_ids)]
                    for cid, cpos in zip(doc_chunk_ids, upper_pts[: len(doc_chunk_ids)]):
                        positions[cid] = np.array(cpos)
                        book_chunk_pts.append(positions[cid])

                if book_chunk_pts:
                    self.book_chunks[slug] = book_chunk_pts

                # Entity / topic / keyword → loose cloud above canopy
                canopy_z = trunk_height + self.canopy_lift
                canopy_center = np.array([bx, by, canopy_z])
                floaters = [
                    n
                    for n in book_nodes
                    if n.kind in ("entity", "topic", "keyword") and n.id not in positions
                ]
                if floaters:
                    cloud_r = branch_length * 1.1 if n_branches else self.branch_radius
                    cloud_pts = fibonacci_sphere(
                        len(floaters), radius=cloud_r, center=canopy_center
                    )
                    for n, pos in zip(floaters, cloud_pts):
                        positions[n.id] = np.array(pos)

        # Orphans (anything still unplaced)
        orphans = [n for n in nodes if n.id not in positions]
        if orphans:
            orphan_pts = fibonacci_sphere(len(orphans), radius=5.0, center=np.zeros(3))
            for n, pos in zip(orphans, orphan_pts):
                positions[n.id] = np.array(pos)

        return positions


#: Bins across a diary period in :func:`diary_periods`: about one per week.
PERIOD_BINS = 53


def diary_periods(
    nodes: list[LayoutNode],
    edges: list[LayoutEdge],
    entry_times: dict[str, str] | None = None,
    bins: int = PERIOD_BINS,
) -> list[dict[str, object]]:
    """
    A diary's period limbs, compact enough to ship to the web forest.

    Groups entries exactly as :meth:`ForestLayout.compute` does (calendar years
    when dated, equal runs of file order otherwise) and counts each period's
    chunks into *bins* equal slices of its limb, by each entry's fraction along
    it.  The web forest rebuilds the same limbs from this without the graph.

    :param nodes: Nodes of one book.
    :param edges: Edges of the same book.
    :param entry_times: ``{document id: ISO timestamp}`` from ``load_entry_times``.
    :param bins: Slices per limb.
    :return: ``[{"label", "entries", "bins"}]`` earliest first, with trailing
        empty bins dropped; empty for a book that is not entry-structured.
    """
    docs = [n for n in nodes if n.kind == "document"]
    if any(n.kind == "section" for n in nodes) or len(docs) < 2:
        return []
    kinds = {n.id: n.kind for n in nodes}
    chunks: Counter[str] = Counter(
        e.src for e in edges if e.rel == "CONTAINS" and kinds.get(e.dst) == "chunk"
    )
    layout = ForestLayout(entry_times=entry_times)
    periods: list[dict[str, object]] = []
    for label, members in layout._period_groups(docs):
        counts = [0] * bins
        for node, fraction in zip(members, layout._entry_fractions(members, label.isdigit())):
            counts[min(int(fraction * bins), bins - 1)] += chunks[node.id]
        while counts and not counts[-1]:
            counts.pop()
        periods.append({"label": label, "entries": len(members), "bins": counts})
    return periods


# ---------------------------------------------------------------------------
# Scene description
# ---------------------------------------------------------------------------


@dataclass
class SceneFilters:
    """Which node kinds and edge relations the scene should draw.

    :param show_sections: Draw ``section`` (branch) nodes.
    :param show_chunks: Draw ``chunk`` (leaf) nodes.
    :param show_entities: Draw ``entity`` / ``keyword`` nodes — the gold spores.
    :param show_topics: Draw ``topic`` nodes — the blue pollen cloud.  Separate
        from *show_entities* because the two answer different questions: what
        the book names, versus what it is about.
    :param show_contains: Draw ``CONTAINS`` structural edges.
    :param show_similar: Draw ``SIMILAR_TO`` semantic arcs.
    :param show_next: Draw ``NEXT`` sequential arcs.
    """

    show_sections: bool = True
    show_chunks: bool = True
    show_entities: bool = False
    show_topics: bool = False
    show_contains: bool = False
    show_similar: bool = False
    show_next: bool = False

    def visible_kinds(self) -> set[str]:
        """Node kinds this filter set admits (``document`` is always drawn)."""
        kinds: set[str] = {"document"}
        if self.show_sections:
            kinds.add("section")
        if self.show_chunks:
            kinds.add("chunk")
        if self.show_entities:
            kinds.update(("entity", "keyword"))
        if self.show_topics:
            kinds.add("topic")
        return kinds

    def visible_rels(self) -> set[str]:
        """Edge relations this filter set admits."""
        rels: set[str] = set()
        if self.show_contains:
            rels.add("CONTAINS")
        if self.show_similar:
            rels.add("SIMILAR_TO")
        if self.show_next:
            rels.add("NEXT")
        return rels


# ---------------------------------------------------------------------------
# Organic hero tree — the light-field subject
# ---------------------------------------------------------------------------

#: Growth bias per genre: the upward pull of the genre's species
#: (:data:`GENRE_SPECIES`).  Trees now grow with their species' whole habit;
#: this stays for callers that only want the tropism.
GENRE_TROPISM: dict[str, tuple[float, float, float]] = {
    genre: (0.0, 0.0, SPECIES[species].tropism) for genre, species in GENRE_SPECIES.items()
}
DEFAULT_TROPISM: tuple[float, float, float] = (0.0, 0.0, SPECIES[DEFAULT_SPECIES].tropism)

WOOD_COLOR = "#6B4A2E"

#: Chunk count at which leaves render at full size; denser crowns scale down.
LEAF_REFERENCE_COUNT: int = 600

#: Most spores drawn per halo.  A halo reads as a cloud rather than a count, so
#: past a couple of hundred glyphs more ink buys nothing and costs the tree.
#: Measured on Hamlet against a spore-free render: an uncapped halo leaves 38%
#: of the foliage legible, 350 leaves 64%, and 200 leaves ~68%.
SPORE_CAP: int = 200

#: Spore radius as a fraction of the (already density-scaled) leaf radius.
#: Below 1.0 so the halo always reads as finer than the foliage.
SPORE_LEAF_RATIO: float = 0.45

#: Spore alpha.  Not a free dial: below about 0.2 the spores stop being visible
#: while still veiling the crown, which is strictly worse than not drawing them
#: — so this stays high enough to earn the foliage it costs.  Depth peeling was
#: tried and changes nothing here; the cost is coverage, not draw order.
SPORE_OPACITY: float = 0.38


@dataclass(frozen=True)
class Season:
    """A seasonal look for the foliage, wood, and sky.

    :param foliage: Leaf colours, sampled per leaf so a canopy varies the way
        a real one does rather than reading as one flat green.
    :param density: Fraction of chunks that keep a leaf.  Winter drops most of
        them, which is the point — bare wood is where the pipe model shows.
    :param wood: Branch colour.
    :param sky: Background gradient, ``(bottom, top)``.
    """

    foliage: tuple[str, ...]
    density: float = 1.0
    wood: str = WOOD_COLOR
    sky: tuple[str, str] = (SKY_BOTTOM, SKY_TOP)


#: Foliage seasons.  Summer is the default and matches the original palette.
SEASONS: dict[str, Season] = {
    "spring": Season(
        foliage=("#A8E063", "#7FD14B", "#C6F08A", "#F7C8DD", "#FFF3B0"),
        wood="#6B4A2E",
        sky=("#16213e", "#1f3a5f"),
    ),
    "summer": Season(
        foliage=("#90EE90", "#5FBF5F", "#77DD77", "#3E9B4F"),
    ),
    "autumn": Season(
        foliage=("#E8A33D", "#D95F30", "#B3341F", "#F0C75E", "#8C6A3F", "#6B8F3A"),
        wood="#5C3D24",
        sky=("#2a1a2e", "#3a2440"),
    ),
    "winter": Season(
        foliage=("#8C7A5E", "#A89880", "#D7E3EA"),
        density=0.10,
        wood="#7A6A58",
        sky=("#101725", "#1b2a3d"),
    ),
}
DEFAULT_SEASON = "summer"


# ---------------------------------------------------------------------------
# Tree geometry — one placement, two renderers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TreeGeometry:
    """
    Where a book's wood, leaves and spores go, with nothing drawn yet.

    The placement half of :func:`build_tree_scene`, separated out so a second
    renderer can reach it.  Everything here is plain NumPy and hex colour
    strings: no ``pv.Plotter``, no meshes, no tessellation.  PyVista turns it
    into actors; :mod:`gutenberg_kg.povscene` turns the same numbers into
    POV-Ray primitives, and because both start here the two backends cannot
    quietly grow different trees.

    :param skeleton: Grown skeleton, radii already assigned.
    :param layout: The :class:`ForestLayout` that placed the crown.
    :param positions: Node ID → position, shifted so the tree stands at the
        origin.
    :param crown: ``(M, 3)`` chunk positions the skeleton grew toward.
    :param palette: The :class:`Season` in force.
    :param leaf_points: ``(L, 3)`` chunks that kept a leaf — the whole crown
        except in winter, which thins it.
    :param leaf_tint: ``(L,)`` index into ``palette.foliage``, one per leaf.
    :param leaf_radius: Leaf radius after density scaling, in scene units.
    :param spores: ``{kind: (points (S, 3), radius)}`` for the halo kinds
        actually enabled.
    :param title: One-line stats banner.
    :param counts: Node count per kind.
    :param trunk_height: Schematic trunk height, a useful focal-plane height.
    :param species: The tree species (:data:`GENRE_SPECIES`), which picks the
        bark and leaf shape a renderer draws.
    """

    skeleton: Skeleton
    layout: ForestLayout
    positions: dict[str, np.ndarray]
    crown: np.ndarray
    palette: Season
    leaf_points: np.ndarray
    leaf_tint: np.ndarray
    leaf_radius: float
    spores: dict[str, tuple[np.ndarray, float]]
    title: str
    counts: Counter
    trunk_height: float
    species: str = DEFAULT_SPECIES

    @property
    def leaf_colors(self) -> list[str]:
        """:return: One hex colour per leaf, resolved through the palette."""
        return [self.palette.foliage[int(i)] for i in self.leaf_tint]


def grow_tree_geometry(
    nodes: list[LayoutNode],
    edges: list[LayoutEdge],
    *,
    slug: str,
    genre: str = "unknown",
    entry_times: dict[str, str] | None = None,
    filters: SceneFilters | None = None,
    season: str = DEFAULT_SEASON,
    tip_radius: float = 0.05,
    leaf_size: float = 0.32,
    progress: Callable[[str], None] | None = None,
) -> TreeGeometry:
    """
    Lay out one book and grow a skeleton to reach it, without drawing anything.

    The schematic layout places the crown; space colonization then grows a
    skeleton *to reach it*, so every limb is a real structural path and the
    canopy's shape is the book's shape.

    :param nodes: Nodes of one book (IDs namespaced by *slug*).
    :param edges: Edges of the same book.
    :param slug: Book slug; seeds growth so the tree is reproducible.
    :param genre: Genre name, which selects the tree species
        (:data:`GENRE_SPECIES`) and so the crown's envelope and growth habit.
    :param entry_times: ``{document id: ISO timestamp}`` from
        :func:`load_entry_times`; grows a dated book's limbs as calendar years.
    :param filters: Only ``show_entities`` and ``show_topics`` are consulted;
        they decide which spore halos are placed at all.
    :param season: Key into :data:`SEASONS`.
    :param tip_radius: Radius of leaf-bearing twigs, in scene units.
    :param leaf_size: Leaf radius before density scaling.
    :param progress: Optional ``fn(message)`` progress callback.
    :return: The placed :class:`TreeGeometry`.
    :raises ValueError: If *season* is unknown, or the book has no chunks to
        grow toward.
    """
    filters = filters or SceneFilters()
    report = progress or (lambda _msg: None)
    if season not in SEASONS:
        raise ValueError(f"Unknown season {season!r}; choose from {', '.join(SEASONS)}")
    palette = SEASONS[season]

    report("Laying out crown...")
    layout = ForestLayout(book_genre_map={slug: genre}, entry_times=entry_times)
    positions = layout.compute(nodes, edges)
    for label, count in layout.book_periods.get(slug, [])[:1]:
        report(f"{len(layout.book_periods[slug])} period limbs (first: {label}, {count} entries)")

    base, trunk_height = layout.book_trunks.get(slug, (np.zeros(3), 10.0))
    # Stand the tree at the origin: a hero shot frames one subject, and the
    # grove annulus would otherwise park it hundreds of units off-axis.
    shift = np.array([base[0], base[1], 0.0])
    positions = {nid: p - shift for nid, p in positions.items()}
    root = np.zeros(3)

    crown = np.asarray([positions[n.id] for n in nodes if n.kind == "chunk" and n.id in positions])
    if crown.size == 0:
        raise ValueError(f"{slug}: no chunk positions to grow toward")

    species = species_for(genre)
    habit = layout.book_habits.get(slug) or book_habit(slug, genre)
    report(f"Growing a {species} toward {len(crown):,} chunks...")
    skeleton = grow_tree(crown, root, key=slug, tip_radius=tip_radius, habit=habit)
    # Droop carries each chunk with its twig: leaves and chunk nodes follow.
    if skeleton.crown is not None:
        crown = skeleton.crown
        chunk_ids = [n.id for n in nodes if n.kind == "chunk" and n.id in positions]
        positions.update(zip(chunk_ids, crown))
    if skeleton.attractors_used < skeleton.attractors_total:
        report(
            f"Grew toward {skeleton.attractors_used:,} of {skeleton.attractors_total:,} "
            f"chunks (crown subsampled); every chunk still gets a leaf."
        )

    # A fixed leaf size tiles a dense crown into an opaque shell that hides the
    # wood entirely.  Shrink with count so a 19,000-chunk diary reads as foliage
    # with branches visible through it, the way a canopy actually does.
    leaf_scale = min(1.0, (LEAF_REFERENCE_COUNT / max(len(crown), 1)) ** (1.0 / 3.0))
    leaf_rng = np.random.default_rng(seed_from_key(f"{slug}:{season}"))
    kept = crown
    if palette.density < 1.0:
        n_kept = max(1, int(round(len(crown) * palette.density)))
        kept = crown[leaf_rng.choice(len(crown), size=n_kept, replace=False)]
    tint = leaf_rng.integers(0, len(palette.foliage), len(kept)).astype(float)
    leaf_radius = leaf_size * leaf_scale

    # Spores: bright off-plane points, the best depth cue in the scene and the
    # hook for query illumination later.  The schematic layout parks them in a
    # tight ball above the canopy, which at tree scale reads as a golf ball on
    # a stick; here they surround the crown as a halo.
    #
    # Entities and topics get their own halo, since one gold cloud conflated
    # what a book *names* with what it is *about* and wasted the blue the topic
    # kind already carried.  Topics sit further out so the two stay separable.
    #
    # Both are capped at SPORE_CAP.  Drawing one glyph per node cannot work at
    # corpus scale — Pepys has 7,065 entities and 7,287 topics against 18,757
    # leaves, so the halo simply buries the tree it is meant to annotate.  A
    # halo reads as a cloud, not as a count, so a deterministic sample carries
    # the same meaning at a fraction of the ink.
    spores: dict[str, tuple[np.ndarray, float]] = {}
    for kind, enabled, spread in (
        ("entity", filters.show_entities, 1.0),
        ("topic", filters.show_topics, 1.3),
    ):
        if not enabled:
            continue
        n_spores = sum(1 for n in nodes if n.kind == kind)
        if not n_spores:
            continue
        n_drawn = min(n_spores, SPORE_CAP)
        spore_pts = _crown_halo(
            n_drawn, crown * spread, seed=seed_from_key(f"{slug}:{kind}-spores")
        )
        # Sized against the leaves rather than against their own count, so the
        # halo always reads as finer than the foliage it surrounds.
        spore_size = leaf_radius * SPORE_LEAF_RATIO * (KIND_SIZE[kind] / KIND_SIZE["entity"])
        spores[kind] = (spore_pts, spore_size)

    counts = Counter(n.kind for n in nodes)
    trunk_r = float(skeleton.radii[0]) if skeleton.radii is not None else 0.0
    title = (
        f"{slug} | {genre} ({species}) | chunks={counts.get('chunk', 0)}  "
        f"limbs={skeleton.n_nodes}  trunk r={trunk_r:.2f}"
    )
    return TreeGeometry(
        skeleton=skeleton,
        layout=layout,
        positions=positions,
        crown=crown,
        palette=palette,
        leaf_points=kept,
        leaf_tint=tint,
        leaf_radius=leaf_radius,
        spores=spores,
        title=title,
        counts=counts,
        trunk_height=float(trunk_height),
        species=species,
    )
