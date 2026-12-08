"""Compile the locked A2 Lite topology into a bounded loader validation table."""
import json
from pathlib import Path

root = Path(__file__).parent
nodes = []

def walk(path, value):
    kind = ('O' if isinstance(value, dict) else 'A' if isinstance(value, list)
            else 'Z' if value is None else 'B' if isinstance(value, bool)
            else 'S' if isinstance(value, str) else 'N')
    nodes.append((path, kind, value))
    if isinstance(value, dict):
        for key, child in value.items():
            walk(path + '/' + key.replace('~', '~0').replace('/', '~1'), child)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            walk(path + '/' + str(index), child)

walk('', json.loads((root / 'a2_lite_shape.json').read_text()))
assert len(nodes) <= 512
rows = []
for path, kind, value in nodes:
    number = repr(float(value)) if kind in 'NB' else '0.0'
    string = json.dumps(value) if kind == 'S' else '0'
    rows.append('    {%s, %s, %s, %s},' % (json.dumps(path), repr(kind), number, string))
(root / 'nam_schema.inc').write_text(
    '/* Generated from a2_lite_shape.json; regenerate when the supported kernel changes. */\n'
    'static const Schema schema[] = {\n' + '\n'.join(rows) + '\n};\n', encoding='ascii')
print('Generated', len(nodes), 'schema nodes')
