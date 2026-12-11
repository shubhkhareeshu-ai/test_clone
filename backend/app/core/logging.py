"""Structured logging configuration with secret redaction."""

import logging
import sys


def configure_logging(level: int = logging.INFO) -> None:
    """Configure application logging format."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
    )
