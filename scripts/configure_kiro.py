"""Generate a workspace MCP config using the active Python executable.

Prints JSON by default; --write writes only when no existing workspace config
would be overwritten. Use either this direct MCP config or the Power, not both.
"""
import argparse
import json
from pathlib import Path
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--write', action='store_true')
args = parser.parse_args()
config = {'mcpServers': {'aftermath': {'command': sys.executable,
          'args': ['-m', 'kiro_aftermath.mcp_bridge']}}}
text = json.dumps(config, indent=2) + '\n'
if args.write:
    target = Path(__file__).resolve().parents[1] / '.kiro/settings/mcp.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8') as file:
        file.write(text)
    print(target)
else:
    print(text, end='')
