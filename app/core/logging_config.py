"""Logging configuration for the FastAPI backend.

We set up a module‑level ``logger`` named ``app``.  The formatter prints a
human‑readable line but can be easily switched to JSON by adjusting the
``Formatter``.
"""

import logging
import sys

# Create a logger for the whole application
logger = logging.getLogger("app")
logger.setLevel(logging.INFO)

# Ensure we don't add duplicate handlers if this module is reloaded
if not logger.handlers:
    handler = logging.StreamHandler(stream=sys.stdout)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
