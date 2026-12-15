"""Offline switch: with STORECHECK_OFFLINE=1 (or --offline) the tool refuses everything that could leave this machine.

Scanning a folder or a built app, the report, patches, privacy draft, checklist, prompt and the local web page never use
the network. What does: cloning a GitHub link in the web page, and an LLM endpoint that is not on this machine. Offline
mode turns both off, even when --allow-remote-llm is given.
"""
from __future__ import annotations

import os

ENV = "STORECHECK_OFFLINE"


def is_offline() -> bool:
    return os.environ.get(ENV, "").strip().lower() in ("1", "true", "yes", "on")


def set_offline() -> None:
    os.environ[ENV] = "1"
