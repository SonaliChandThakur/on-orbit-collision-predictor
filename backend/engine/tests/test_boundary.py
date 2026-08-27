"""The engine must not depend on Django.

This is an architectural rule, so it gets an architectural test. Without one the
boundary erodes the first time someone reaches for ``settings`` to grab a
default - which is exactly how the previous layout ended up importing
``django.conf`` from inside the inference path while the documentation claimed
otherwise.
"""

import ast
import unittest
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_ROOTS = {"django", "rest_framework", "config", "accounts", "conjunctions", "monitoring", "common"}


def python_sources() -> list[Path]:
    """Every module in the engine except this test package."""
    return [
        path
        for path in ENGINE_ROOT.rglob("*.py")
        if "tests" not in path.relative_to(ENGINE_ROOT).parts
    ]


def imported_roots(source: Path) -> set[str]:
    """Top-level package names imported by a module, absolute imports only."""
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    roots: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            # level > 0 is a relative import, which is by definition within the
            # engine and therefore always allowed.
            if node.level == 0 and node.module:
                roots.add(node.module.split(".")[0])

    return roots


class EngineIsFrameworkAgnosticTests(unittest.TestCase):
    def test_no_module_imports_django_or_the_web_layer(self):
        offenders: list[str] = []

        for source in python_sources():
            forbidden = imported_roots(source) & FORBIDDEN_ROOTS
            if forbidden:
                relative = source.relative_to(ENGINE_ROOT)
                offenders.append(f"{relative}: {', '.join(sorted(forbidden))}")

        self.assertEqual(
            offenders,
            [],
            "engine/ must not import Django or any app package, but these modules do:\n  "
            + "\n  ".join(offenders),
        )

    def test_engine_is_importable_without_django_settings(self):
        # Importing the public surface must not require DJANGO_SETTINGS_MODULE.
        # `assess` reaching for settings would raise ImproperlyConfigured here.
        import engine

        self.assertTrue(callable(engine.assess))
        self.assertTrue(callable(engine.foster_probability))

    def test_sources_were_actually_scanned(self):
        # A rule that silently checks nothing is worse than no rule.
        self.assertGreater(len(python_sources()), 5)
