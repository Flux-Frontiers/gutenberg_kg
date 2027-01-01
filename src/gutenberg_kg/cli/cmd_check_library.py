# © 2026 Eric G. Suchanek, PhD -- Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""check-library subcommand -- is a built bundle fit to ship?"""

from __future__ import annotations

from pathlib import Path

import click

from gutenberg_kg.build_corpus import restore_verse_text, write_chunk_gaps
from gutenberg_kg.cli.main import cli
from gutenberg_kg.cli.options import CORPUS_ROOT, REPO_ROOT
from gutenberg_kg.library_check import library_problems


@cli.command("check-library")
@click.option("--bundle", default="gutenberg-all", show_default=True, help="Bundle under bundles/.")
@click.option(
    "--repair",
    is_flag=True,
    help="First put back missing verse numbers and spacing from corpus/. No re-embedding.",
)
def check_library(bundle: str, repair: bool) -> None:
    """Check a built bundle's reading text and word index against corpus/.

    Verse numbers and the spacing between chunks must match the source, and the
    word index must leave verse numbers out. Exits 1 when they do not.
    \f

    :param bundle: Bundle name under ``bundles/``.
    :param repair: Restore the reading text before checking.
    :raises click.ClickException: If the bundle is missing or not fit to ship.
    """
    graph = REPO_ROOT / "bundles" / bundle / ".dockg" / "graph.sqlite"
    if not graph.is_file():
        raise click.ClickException(f"no library at {graph.relative_to(REPO_ROOT)}")
    if not CORPUS_ROOT.is_dir():
        raise click.ClickException(f"no corpus at {CORPUS_ROOT} to check against")
    if repair:
        click.echo(f"verse chunks restored: {restore_verse_text(graph, CORPUS_ROOT):,}")
        click.echo(f"chunk gaps recorded: {write_chunk_gaps(graph, CORPUS_ROOT):,}")
    problems = library_problems(graph, CORPUS_ROOT)
    if problems:
        raise click.ClickException(
            f"{Path('bundles') / bundle} is not fit to ship:\n"
            + "\n".join(f"  - {p}" for p in problems)
            + f"\nTry: gutenkg check-library --bundle {bundle} --repair"
        )
    click.echo(f"{Path('bundles') / bundle}: verse numbers, spacing and word index are right")
