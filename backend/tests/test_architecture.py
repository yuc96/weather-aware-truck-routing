"""The domain and application layers stay free of Django, HTTP, and adapters."""

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DOMAIN = BACKEND / "planner" / "domain"
APPLICATION = BACKEND / "planner" / "application"

FORBIDDEN_ROOTS = {"django", "rest_framework", "httpx", "requests", "spotter"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_domain_imports_only_the_standard_library_and_itself() -> None:
    for path in DOMAIN.rglob("*.py"):
        for name in _imports(path):
            root = name.split(".", 1)[0]
            assert root not in FORBIDDEN_ROOTS, f"{path.name} imports {name}"
            assert not name.startswith("planner.application"), path.name
            assert not name.startswith("planner.infrastructure"), path.name


def test_application_does_not_import_adapters_or_django() -> None:
    for path in APPLICATION.rglob("*.py"):
        for name in _imports(path):
            root = name.split(".", 1)[0]
            assert root not in FORBIDDEN_ROOTS, f"{path.name} imports {name}"
            assert not name.startswith("planner.infrastructure"), path.name
