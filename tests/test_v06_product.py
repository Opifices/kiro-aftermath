"""v0.6 executable demonstration, hook, UI and packaging regressions.

These tests assert *local mock* outcomes only. Kiro runtime integration is not
covered by this suite and no mock receipt is a vendor attestation.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from kiro_aftermath.db import connect

ROOT = Path(__file__).resolve().parents[1]


def test_contrast_three_strategies_with_independent_provider_databases(client, tmp_path):
    reply=client.post('/v1/demo/contrast')
    assert reply.status_code == 200, reply.text
    data=reply.json()
    assert data['scope'] == 'ISOLATED_LOCAL_SIMULATION_ONLY'
    assert data['not_a_real_vendor_comparison'] is True
    result={r['id']: r for r in data['comparisons']}
    assert result['naive']['remote_effects'] == 2
    assert result['naive']['retry_executed'] is True
    assert result['guarded']['remote_effects'] == 1
    assert result['guarded']['retry_executed'] is False
    assert result['guarded']['decision'] in ('BLOCK','NEED_OBSERVATION')
    assert result['dedup']['remote_effects'] == 1
    assert result['dedup']['created_second_effect'] is False
    assert result['dedup']['retry_executed'] is True
    # The comparison uses temporary DBs and never dispatches to the active provider.
    with connect(str(tmp_path/'provider.db')) as db:
        assert db.execute('SELECT COUNT(*) FROM remote_effects').fetchone()[0] == 0


def test_contrast_requires_local_demo_bearer(client):
    reply=client.post('/v1/demo/contrast',headers={'Authorization':'Bearer wrong'})
    assert reply.status_code == 401


def test_no_cloudflare_runtime_or_external_scripts(client):
    html=client.get('/demo').text
    assert '/cdn-cgi/' not in html
    assert 'rocket-loader' not in html
    assert 'fe051423' not in html
    assert '<script defer src="/assets/app.js"></script>' in html
    assert 'https://cdn.' not in html
    js=client.get('/assets/app.js')
    assert js.status_code == 200
    assert 'const guideActions=[prepare,dispatch,preview,observe,contrast]' in js.text
    assert 'ghostCard' in js.text
    assert 'result.classification' in js.text


def test_ghost_operation_only_rendered_when_timeout_and_effect_unknown(client):
    js=client.get('/assets/app.js').text
    assert "hasTimeout && knowledge.effect_knowledge==='UNKNOWN'" in js
    assert "knowledge.effect_knowledge==='EFFECT_CONFIRMED'" in js
    assert 'aria-live="polite"' in client.get('/demo').text


def test_local_ui_has_certificates_impact_comparison_and_guided_steps(client):
    html=client.get('/demo').text
    for anchor in ('guideSteps','ghostCard','decisionResult','receipt','impactGraph',
                   'contrastGrid','recoveryPlan','agentLane','providerLane','notice'):
        assert f'id="{anchor}"' in html
    assert html.count('data-step=') == 5
    assert 'ISOLATED_LOCAL_SIMULATION_ONLY' not in html  # only appears in generated data


def test_configured_hooks_are_genuine_kiro_v1_files():
    hooks=ROOT/'.kiro/hooks'
    seen=[]
    for filename in sorted(hooks.glob('*.json')):
        doc=json.loads(filename.read_text())
        assert doc['version']=='v1'
        for item in doc['hooks']:
            assert item['trigger'] in {'PreToolUse','PostFileSave'}
            assert item['action']['type']=='command'
            assert 'python ' in item['action']['command']
            seen.append(item['trigger'])
    assert sorted(seen) == ['PostFileSave','PreToolUse']
    assert (ROOT/'.kiro/specs/release-safety/tasks.md').is_file()


def hook_event(tool: str) -> subprocess.CompletedProcess[str]:
    script=ROOT/'scripts/kiro_pretool_guard.py'
    return subprocess.run([sys.executable,str(script)],input=json.dumps({
        'hook_event_name':'PreToolUse', 'tool_name':tool, 'tool_input':{},
    }),capture_output=True,text=True)


def test_pretool_hook_rejects_known_raw_mutations():
    for tool in ('mcp_aws_cloudformation_update_stack',
                 'mcp_aws_cloudformation_delete_stack','mcp_stripe_refunds_create'):
        result=hook_event(tool)
        assert result.returncode == 2
        assert 'protected gateway' in result.stderr


def test_pretool_hook_does_not_grant_agent_permissions():
    for tool in ('mcp_other_query', 'mcp_other_read','mcp_kiro_aftermath_aftermath_inspect_effect'):
        result=hook_event(tool)
        assert result.returncode == 0
        assert 'allow' not in result.stdout.lower()
        assert 'permissionDecision' not in result.stdout


def test_pretool_hook_fails_closed_on_corrupted_event():
    result=subprocess.run([sys.executable,str(ROOT/'scripts/kiro_pretool_guard.py')],
                          input='not json',capture_output=True,text=True)
    assert result.returncode == 2


def test_version_is_consistent_between_manifest_api_and_package(client):
    project=json.loads((ROOT/'plugin.json').read_text())
    assert project['version']=='1.2.0-rc.1'
    assert not (ROOT/'power').exists()
    assert client.get('/healthz').json()['version']=='1.2.0rc1'
    assert client.get('/openapi.json').json()['info']['version']=='1.2.0rc1'
    assert '/v1/demo/contrast' in client.get('/openapi.json').json()['paths']
