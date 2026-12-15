"""Fast check that every relative import in the backend points at a name that exists.

Catches mistakes such as importing a function from the wrong module without starting the app.
Needs only the standard library:   python scripts/check_imports.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "backend" / "app"


def defined_names(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in node.names)
    return names


def main() -> int:
    problems = []
    for path in sorted(ROOT.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.ImportFrom) and node.level and node.module):
                continue
            base = path.parent
            for _ in range(node.level - 1):
                base = base.parent
            target = base.joinpath(*node.module.split("."))
            module = target.with_suffix(".py") if target.with_suffix(".py").is_file() else target / "__init__.py"
            if not module.is_file():
                problems.append(f"{path.relative_to(ROOT)}: module '{'.' * node.level}{node.module}' not found")
                continue
            have = defined_names(module)
            for alias in node.names:
                if alias.name != "*" and alias.name not in have and not (module.parent / f"{alias.name}.py").is_file():
                    problems.append(f"{path.relative_to(ROOT)}: cannot import '{alias.name}' from '{'.' * node.level}{node.module}'")
    print("\n".join(problems) if problems else "All backend relative imports resolve.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
