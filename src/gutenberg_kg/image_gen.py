"""Image generation through an image server, and the scene rewrite before it.

  generate_via_server()      HTTP call to a running image server
  discover_image_endpoint()  find one that is up on this machine
  vlm_rewrite()              turn corpus text into an image prompt

The servers themselves are imagewright's (``imagewright serve``); `make
image-server` and `make sdxl-server` start them. This module is the client
side only and loads no model.

Environment variables
---------------------
GUTENKG_IMAGE_STEPS      Inference steps (default: 4)
GUTENKG_IMAGE_SIZE       Default output size WIDTHxHEIGHT (default: 1536x1024)
GUTENKG_IMAGE_ENDPOINT   Base URL of a running image server, read by the
                         callers of this module (`gutenkg imagine`, the MCP
                         image tools). Example: http://localhost:8090
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL.Image import Image as PILImage

_DEFAULT_STEPS = 4
_DEFAULT_SIZE = "1536x1024"
_DEFAULT_DIMS = (1536, 1024)


def _parse_size(size: str | None) -> tuple[int, int] | None:
    """Parse an explicit ``"WIDTHxHEIGHT"`` string into an ``(width, height)`` pair.

    :param size: Size string such as ``"768x512"`` (case-insensitive ``x``), or None.
    :returns: ``(width, height)`` when *size* parses to two positive ints, else None.
    """
    if not size:
        return None
    try:
        w_str, h_str = size.lower().split("x", 1)
        width, height = int(w_str), int(h_str)
    except (ValueError, AttributeError):
        return None
    if width <= 0 or height <= 0:
        return None
    return width, height


#: Endpoints probed when nothing is configured, in preference order — the two
#: ports `make up` actually binds: FLUX/mflux on 8090, SDXL-Lightning on 8091.
#: Which one is running depends on the host, and the Makefile already picks
#: between them, so asking the user to name a port they did not choose is
#: friction over a fact the machine can establish in a few milliseconds.
DEFAULT_IMAGE_ENDPOINTS: tuple[str, ...] = (
    "http://localhost:8090",
    "http://localhost:8091",
)


def discover_image_endpoint(
    candidates: tuple[str, ...] = DEFAULT_IMAGE_ENDPOINTS,
    timeout: float = 1.5,
) -> str | None:
    """
    Find a local image server that is actually up.

    Tries ``/health`` first and falls back to ``/v1/models``.  imagewright's
    servers answer both, but a third-party mflux-serve will only answer the
    model listing.  Falling back costs one extra request against a port that
    is live either way.

    A connection refused, a timeout, or any non-200 all mean "not this one".

    :param candidates: Base URLs to try, in order.
    :param timeout: Per-candidate timeout in seconds.
    :return: The first responding base URL, or None if none answered.
    """
    # Imported here, not at module level, so importing this module stays cheap.
    from imagewright import discover_image_endpoint as _discover

    return _discover(candidates, timeout)


#: The repo's VLLM_MODEL default (scripts/check_pins.py keeps them equal), used
#: when neither SYNTH_MODEL nor VLLM_MODEL is set: kg_utils' own fallback is a
#: 4B that cannot follow the rewrite prompt's accuracy rules.
_DEFAULT_VLM_MODEL = "Qwen3-8B-MLX-4bit"


def vlm_rewrite(
    corpus_text: str,
    *,
    model: str | None = None,
) -> tuple[str, str | None]:
    """Rewrite corpus prose into a visual image-generation prompt.

    Uses the same synthesizer as written answers and the worker's ``rewrite``
    op (kg_utils, configured by ``SYNTH_*``/``VLLM_*``), so the CLI, the MCP
    server and the worker all reach the same server with the same key.

    :param corpus_text: Historical text to rewrite as a visual scene description.
    :param model: Model ID. Falls back to SYNTH_MODEL, VLLM_MODEL, then
                  _DEFAULT_VLM_MODEL.
    :returns: (prompt, error) -- prompt is the rewritten text (or corpus_text on
              failure); error is None on success or a short message describing
              the failure.
    """
    # Imported here, not at module level, so importing this module stays cheap.
    from kg_utils.synthesis import text_synthesizer_from_env

    from gutenberg_kg.synthesis_prompts import IMAGE_REWRITE_SYSTEM, image_rewrite_input

    mdl = (
        model or os.environ.get("SYNTH_MODEL") or os.environ.get("VLLM_MODEL") or _DEFAULT_VLM_MODEL
    )
    try:
        return text_synthesizer_from_env().rewrite_for_image(
            image_rewrite_input(corpus_text), model=mdl, system=IMAGE_REWRITE_SYSTEM
        )
    except Exception as exc:  # noqa: BLE001
        return corpus_text, str(exc)


def generate_via_server(
    prompt: str,
    *,
    server_url: str,
    size: str | None = None,
    seed: int | None = None,
    steps: int | None = None,
) -> PILImage:
    """Generate an image by calling a running image server (``imagewright serve``).

    The request goes through imagewright's client, which needs only httpx and
    pillow, so this is safe to call from a Linux container or any environment
    without mflux installed.

    :param prompt: Text description of the image to generate.
    :param server_url: Base URL of the image server, e.g. http://localhost:8090.
    :param size: Output size ``"WIDTHxHEIGHT"`` (default: GUTENKG_IMAGE_SIZE or 1536x1024).
    :param seed: Optional integer seed for reproducibility.
    :param steps: Override inference steps (default: GUTENKG_IMAGE_STEPS or 4).
    :returns: PIL Image decoded from the server response.
    """
    # Imported here, not at module level: see discover_image_endpoint.
    from imagewright import ImageBackend, ImageConfig, ImageSynthesizer

    steps = steps or int(os.environ.get("GUTENKG_IMAGE_STEPS", _DEFAULT_STEPS))
    size = size or os.environ.get("GUTENKG_IMAGE_SIZE", _DEFAULT_SIZE)
    width, height = _parse_size(size) or _DEFAULT_DIMS

    client = ImageSynthesizer(
        ImageConfig(backend=ImageBackend.MFLUX_SERVE, server_url=server_url, steps=steps)
    )
    return client.generate(prompt, size=f"{width}x{height}", seed=seed, steps=steps)
