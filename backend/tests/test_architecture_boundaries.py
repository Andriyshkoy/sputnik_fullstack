import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
SRC_ROOT = BACKEND_ROOT / "src"


@dataclass(frozen=True)
class ImportReference:
    path: Path
    line: int
    module: str


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    reason: str


def python_files(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*.py") if path.is_file())


def parse_python(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def imports_in(path: Path) -> Iterator[ImportReference]:
    tree = parse_python(path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield ImportReference(path, node.lineno, alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                continue
            module = node.module or ""
            if module == "src":
                for alias in node.names:
                    yield ImportReference(path, node.lineno, f"src.{alias.name}")
            elif module:
                yield ImportReference(path, node.lineno, module)


def module_matches(module: str, blocked_module: str) -> bool:
    return module == blocked_module or module.startswith(f"{blocked_module}.")


def relative(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def violation_sort_key(violation: Violation) -> tuple[str, int, str]:
    return (relative(violation.path), violation.line, violation.reason)


def format_violations(violations: Iterable[Violation]) -> str:
    return "\n".join(
        f"{relative(violation.path)}:{violation.line}: {violation.reason}"
        for violation in sorted(violations, key=violation_sort_key)
    )


def test_domain_layer_has_no_infrastructure_imports():
    blocked_modules = (
        "src.core",
        "src.repositories",
        "src.storage",
        "src.models",
        "sqlalchemy",
        "fastapi",
        "celery",
    )

    violations = [
        Violation(
            import_ref.path,
            import_ref.line,
            f"domain imports {import_ref.module}",
        )
        for path in python_files(SRC_ROOT / "domain")
        for import_ref in imports_in(path)
        if any(
            module_matches(import_ref.module, blocked_module)
            for blocked_module in blocked_modules
        )
    ]

    assert not violations, format_violations(violations)


def test_repositories_do_not_own_session_lifecycle():
    forbidden_names = {
        "async_session_maker",
        "default_session_maker",
        "session_maker",
    }
    forbidden_calls = {"begin", "close", "commit", "flush", "rollback"}
    violations: list[Violation] = []

    for path in sorted((SRC_ROOT / "repositories").glob("*.py")):
        if path.name == "__init__.py":
            continue

        tree = parse_python(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    imported_names = {alias.name}
                    if alias.asname:
                        imported_names.add(alias.asname)
                    for name in imported_names & forbidden_names:
                        violations.append(
                            Violation(
                                path,
                                node.lineno,
                                f"imports lifecycle name {name}",
                            )
                        )

            elif isinstance(node, ast.Name) and node.id in forbidden_names:
                violations.append(
                    Violation(path, node.lineno, f"uses lifecycle name {node.id}")
                )

            elif isinstance(node, ast.arg) and node.arg in forbidden_names:
                violations.append(
                    Violation(path, node.lineno, f"accepts lifecycle arg {node.arg}")
                )

            elif isinstance(node, ast.AsyncWith):
                for item in node.items:
                    context_expr = item.context_expr
                    if (
                        isinstance(context_expr, ast.Call)
                        and isinstance(context_expr.func, ast.Name)
                        and context_expr.func.id == "session_maker"
                    ):
                        violations.append(
                            Violation(
                                path,
                                node.lineno,
                                "opens session with session_maker()",
                            )
                        )

            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in forbidden_calls
            ):
                violations.append(
                    Violation(path, node.lineno, f"calls .{node.func.attr}()")
                )

    assert not violations, format_violations(violations)


def test_production_code_does_not_import_legacy_service_facade():
    legacy_module = "src." + "service"
    violations = [
        Violation(
            import_ref.path,
            import_ref.line,
            f"imports {import_ref.module}",
        )
        for path in python_files(SRC_ROOT)
        for import_ref in imports_in(path)
        if module_matches(import_ref.module, legacy_module)
    ]

    assert not violations, format_violations(violations)


def test_no_legacy_worker_module_references_remain():
    legacy_module = "src." + "tasks"
    roots = [
        SRC_ROOT,
        BACKEND_ROOT / "tests",
        PROJECT_ROOT / "docs",
    ]
    files = [
        path
        for root in roots
        if root.exists()
        for path in root.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix in {".py", ".md", ".txt", ".toml", ".ini", ".yml", ".yaml"}
    ]
    files.extend(sorted(PROJECT_ROOT.glob("docker-compose*.yml")))

    violations: list[Violation] = []
    for path in sorted(set(files)):
        if path.suffix == ".py":
            for import_ref in imports_in(path):
                if module_matches(import_ref.module, legacy_module):
                    violations.append(
                        Violation(
                            import_ref.path,
                            import_ref.line,
                            f"imports {import_ref.module}",
                        )
                    )

        for line_number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if legacy_module in line:
                violations.append(
                    Violation(path, line_number, f"references {legacy_module}")
                )

    assert not violations, format_violations(violations)
