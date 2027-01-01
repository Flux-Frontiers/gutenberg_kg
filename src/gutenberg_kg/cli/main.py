"""Root Click group for the GutenbergKG CLI."""

import importlib.metadata

import click


@click.group()
@click.version_option(version=importlib.metadata.version("gutenberg-kg"))
def cli():
    """gutenkg — The Knowledge Press. Download, ingest, and query digitized text corpora."""
    pass


# Import subcommands to register them
from gutenberg_kg.cli import (  # noqa: E402, F401
    cmd_audit,
    cmd_author_voices,
    cmd_authors,
    cmd_build_corpus,
    cmd_build_diaries,
    cmd_bundle,
    cmd_catalog_sync,
    cmd_chat,
    cmd_check_library,
    cmd_chunk_diaries,
    cmd_converse,
    cmd_download,
    cmd_export_embedder,
    cmd_export_swift,
    cmd_export_web_books,
    cmd_export_web_catalog,
    cmd_export_web_moots,
    cmd_genres,
    cmd_ia,
    cmd_imagine,
    cmd_ingest,
    cmd_init,
    cmd_mcp,
    cmd_pov,
    cmd_query,
    cmd_quilt,
    cmd_rebuild,
    cmd_reregister,
    cmd_snapshot,
    cmd_stale,
    cmd_status,
    cmd_viz3d,
    cmd_viz_timeline,
)
