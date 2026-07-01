#!/usr/bin/env python3
"""Thin public CLI for multimodal-discussion-records.

All workflow logic lives in scripts/mdr_core so prompts and users only need one
small entry point while rules remain script-enforced.
"""
from mdr_core.engine import main

if __name__ == "__main__":
    raise SystemExit(main())
