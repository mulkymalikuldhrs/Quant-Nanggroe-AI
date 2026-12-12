import ast
import os
import pathlib
from collections import Counter, defaultdict

ROOT = pathlib.Path('quant_nanggroe')
DOCS = pathlib.Path('docs')
STRATEGY_INVENTORY = DOCS / 'STRATEGY_INVENTORY.md'

def extract_class_info(node, path, module):
    bases = [ast.unparse(b) for b in node.bases]
    methods = {x.name for x in node.body if isinstance(x, ast.FunctionDef)}
    name_attr = None
    description = ''
    required_indicators = []
    registered = False

    for stmt in node.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if not isinstance(target, ast.Name):
                    continue
                if target.id == 'name':
                    try:
                        value = ast.literal_eval(stmt.value)
                    except Exception:
                        continue
                    if isinstance(value, str):
                        name_attr = value
                elif target.id in ('required_indicators', 'required_columns'):
                    try:
                        value = stmt.value
                        if isinstance(value, ast.List):
                            required_indicators = [ast.literal_eval(e) for e in value.elts]
                        else:
                            required_indicators = [ast.literal_eval(value)]
                    except Exception:
                        pass
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            pass

    description = ast.get_docstring(node) or ''
    description = description.splitlines()[0].strip() if description else ''

    for stmt in node.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id in ('required_indicators', 'required_columns'):
                    try:
                        value = stmt.value
                        if isinstance(value, ast.List):
                            required_indicators = [ast.literal_eval(e) for e in value.elts]
                        else:
                            required_indicators = [ast.literal_eval(value)]
                    except Exception:
                        pass

    for stmt in node.body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            if isinstance(stmt.value.func, ast.Attribute):
                if 'StrategyRegistry' in str(stmt.value.func) and 'register' in str(stmt.value.func):
                    registered = True

    return {
        'path': str(path).replace('\\', '/'),
        'module': module,
        'cls': node.name,
        'bases': bases,
        'name': name_attr,
        'description': description,
        'required_indicators': required_indicators,
        'registered': registered
    }

def is_strategy_class(node):
    bases = [ast.unparse(b) for b in node.bases]
    methods = {x.name for x in node.body if isinstance(x, ast.FunctionDef)}
    base_has_strategy = any(b.split('.')[-1].endswith('Strategy') for b in bases)
    has_generate_signal = 'generate_signal' in methods or 'generate_signals' in methods
    return base_has_strategy or has_generate_signal

def classify_path(p):
    # Parts of an absolute Windows path never contain a separator, so the old
    # `'engine/strategies' in parts` test could not match and the `active`
    # category stayed empty. Compare against the relative POSIX path instead.
    root = pathlib.Path(ROOT).resolve()
    try:
        rel = pathlib.Path(p).resolve().relative_to(root).as_posix()
    except ValueError:
        rel = pathlib.Path(p).as_posix()
    parts = rel.split('/')
    if 'archive' in parts and 'archive_wrappers.py' not in p.name and p.name.startswith('archive_'):
        return 'archive'
    if 'quantmuse' in parts and 'builtin.py' in p.name:
        return 'quantmuse'
    if 'ml' in parts and 'strategies.py' in p.name:
        return 'ml'
    if 'adapter.py' in p.name:
        return 'adapters'
    if 'StrategyBase' in p.name or 'BaseStrategy' in p.name:
        return 'base'
    if parts[:1] == ['engine'] and 'strategies' in parts[1:] \
            and 'archive' not in parts and 'tests' not in parts \
            and 'quantmuse' not in parts and 'ml' not in parts:
        return 'active'
    return 'other'

def main():
    inventory = defaultdict(list)
    counts = Counter()

    for root, dirs, files in os.walk(ROOT):
        for file in files:
            if not file.endswith('.py'):
                continue
            path = pathlib.Path(root) / file
            if '__pycache__' in path.parts:
                continue
            module = str(path.relative_to(ROOT)).replace('.py', '')

            try:
                tree = ast.parse(path.read_text(encoding='utf-8'))
            except Exception:
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and is_strategy_class(node):
                    info = extract_class_info(node, path, module)
                    category = classify_path(path)
                    inventory[category].append(info)
                    counts[category] += 1

    DOCS.mkdir(parents=True, exist_ok=True)

    with open(STRATEGY_INVENTORY, 'w', encoding='utf-8') as f:
        f.write('# QNA Strategy Inventory\n')
        f.write('## Summary Counts\n')
        f.write('| Category | Count |\n')
        f.write('|----------|-------|\n')
        for cat, cnt in sorted(counts.items()):
            f.write(f'| {cat} | {cnt} |\n')

        f.write('\n## Active Strategies\n')
        f.write(f"{counts['active']} live strategy classes discovered under "
                "`quant_nanggroe/engine/strategies/` (see `list_strategies()` in "
                "`engine/strategies/__init__.py`).\n")
        f.write('Full list follows with details:\n')
        f.write('| Name | Class | File | Description | Required Inputs | Family | Status |\n')
        f.write('|------|-------|------|-------------|-----------------|--------|--------|\n')
        for info in sorted(inventory['active'], key=lambda x: x['name'] or ''):
            f_name = info['name'] or info['cls']
            f.write(f'| {f_name} | {info["cls"]} | {info["path"]} | {info["description"][:80]} | {", ".join(info["required_indicators"]) if info["required_indicators"] else " — "} | {info["cls"]} | Active |\n')

        f.write('\n## Archive Strategies\n')
        f.write(f"{counts['archive']} archive strategy classes (opt-in behind "
                "`QNA_ALLOW_ARCHIVE=1`; rejected by `create_strategy`).\n")
        f.write('| Name | File | Description | Status |\n')
        f.write('|------|------|-------------|--------|\n')
        for info in sorted(inventory['archive'], key=lambda x: x['name'] or ''):
            f.write(f'| {info["name"] or info["cls"]} | {info["path"]} | {info["description"][:80]} | Archive |\n')

        f.write('\n## QuantMuse Builtins\n')
        f.write('8 builtin strategies (quantmuse/builtin.py)\n')
        f.write('| Name | Description |\n')
        f.write('|------|-------------|\n')
        for info in sorted(inventory['quantmuse'], key=lambda x: x['name'] or ''):
            f.write(f'| {info["name"] or info["cls"]} | {info["description"][:80]} |\n')

        f.write('\n## ML Strategy\n')
        f.write('| Name | Description |\n')
        f.write('|------|-------------|\n')
        for info in sorted(inventory['ml'], key=lambda x: x['name'] or ''):
            f.write(f'| {info["name"] or info["cls"]} | {info["description"][:80]} |\n')

        f.write('\n## Adapter Classes\n')
        f.write('5 adapter classes (strategy wrappers)\n')
        f.write('| Name | File | Description |\n')
        f.write('|------|------|-------------|\n')
        for info in sorted(inventory['adapters'], key=lambda x: x['name'] or ''):
            f.write(f'| {info["name"] or info["cls"]} | {info["path"]} | {info["description"][:80]} |\n')

        f.write('\n## Notes\n')
        f.write('- All strategies default to `CANDIDATE` status until registered in the lifecycle ledger.\n')
        f.write('- Archive strategies are pre-consolidation wrappers; signals are simplistic and not live-tradable.\n')
        f.write('- QuantMuse strategies are experimental; may not be registered in current registry.\n')
        f.write('- ML strategy is experimental and not yet registered.\n')
        f.write('- Adapter classes provide broker-specific signal interfaces but do not implement core strategy logic.\n')
        f.write('- `TRUTH.md` > `CANONICAL.md` > `AGENTS.md` for evidence hierarchy.\n')
        f.write('- Capital remains NO-GO until all admission gates pass with reproducible evidence.\n')

    print(f'Strategy inventory written to {STRATEGY_INVENTORY}')
    print(f'Categories: {dict(counts)}')

if __name__ == '__main__':
    main()