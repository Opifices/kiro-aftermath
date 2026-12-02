"""Verify live API schema, version and package integration artifacts."""
import ast, json, re, sys, tempfile
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kiro_aftermath import __version__
from kiro_aftermath.app import create_app
from kiro_aftermath.contracts import contract_for
with tempfile.TemporaryDirectory() as tmp:
    schema = create_app(str(Path(tmp)/'ledger.db'),str(Path(tmp)/'receiver.db')).openapi()
assert schema == yaml.safe_load((ROOT/'openapi.yaml').read_text()), 'OpenAPI differs from executable'
assert schema['info']['version'] == __version__
assert json.loads((ROOT/'plugin.json').read_text())['version'] == re.sub(r'rc(\d+)$', r'-rc.\1', __version__)
assert not (ROOT/'power').exists()
assert 'LocalDemoBearer' in schema['components']['securitySchemes']
for path, methods in schema['paths'].items():
    for verb, method in methods.items():
        assert method['responses']['200']['content']['application/json']['schema'], path
        assert '409' in method['responses'], path
        if path.startswith('/v1/'):
            assert method['security'] == [{'LocalDemoBearer': []}], path
            assert '404' in method['responses'], path
            if verb in ('post','put','patch'):
                assert {'411','413'} <= method['responses'].keys(), path
assert '410' in schema['paths']['/v1/handoffs/{handoff_id}']['get']['responses']
source = (ROOT/'kiro_aftermath/mcp_bridge.py').read_text()
ast.parse(source)
tools = re.findall(r'@server\.tool\(name="(aftermath_[a-z_]+)"\)',source)
assert len(tools)==len(set(tools))==19
for name in ['requirements','design','tasks']:
    assert (ROOT/f'.kiro/specs/release-safety/{name}.md').exists()
assert (ROOT/'.kiro/steering/recovery-safety.md').exists()
assert len(list((ROOT/'.kiro/hooks').glob('*.json')))==2
for provider in ('MOCK_UNSAFE','MOCK_IDEMPOTENT'):
    assert contract_for(provider).fingerprint.startswith('sha256:')
print(f'PASS: {len(schema["paths"])} typed API paths, {len(tools)} unique MCP registrations, 2 executable simulator contracts, Kiro artifacts')
