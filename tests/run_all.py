"""Zero-dependency test runner for environments without pytest installed."""

from __future__ import annotations

import contextlib
import importlib
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

try:
    import pytest  # noqa: F401
except ModuleNotFoundError:
    shim = types.ModuleType("pytest")

    @contextlib.contextmanager
    def _raises(exc_type: type[BaseException] | tuple[type[BaseException], ...], match: str | None = None):
        try:
            yield
        except exc_type as exc:
            if match is not None and not re.search(match, str(exc)):
                raise AssertionError(f"Expected exception matching {match!r}, got {str(exc)!r}") from exc
            return
        raise AssertionError(f"Expected {exc_type} to be raised, but no exception was raised")

    shim.raises = _raises  # type: ignore[attr-defined]
    sys.modules["pytest"] = shim


def main() -> int:
    test_files = sorted(Path(__file__).parent.glob("test_*.py"))
    passed = 0
    failed = 0

    for path in test_files:
        mod_name = f"tests.{path.stem}"
        mod = importlib.import_module(mod_name)
        for attr in dir(mod):
            if attr.startswith("test_") and callable(getattr(mod, attr)):
                fn = getattr(mod, attr)
                try:
                    fn()
                    print(f"PASS {path.stem}::{attr}")
                    passed += 1
                except Exception as exc:
                    print(f"FAIL {path.stem}::{attr}: {exc}")
                    failed += 1

    print(f"\nSummary: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
