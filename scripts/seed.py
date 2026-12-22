"""Seed the knowledge base into Meko Cloud (or the local mirror) from the CLI."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solveonce.config import Settings
from solveonce.engine import SupportEngine


def main() -> int:
    engine = SupportEngine(settings=Settings.from_env())
    status = engine.status()
    print(f"Backend: {status.get('backend_label')}")
    print(f"Datapack: {status.get('datapack_name')} ({status.get('datapack_id')})")
    result = engine.seed_knowledge()
    print(f"Uploaded {len(result['uploaded'])} docs, skipped {len(result['skipped'])} already present.")
    after = engine.status()
    print(f"Knowledge documents: {after.get('knowledge_documents')} · chunks: {after.get('knowledge_chunks')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
