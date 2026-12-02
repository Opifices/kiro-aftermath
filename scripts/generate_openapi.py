"""Regenerate the published schema from the running application's code."""
import sys, tempfile
from pathlib import Path
import yaml
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from kiro_aftermath.app import create_app
with tempfile.TemporaryDirectory() as tmp:
    spec = create_app(str(Path(tmp)/'ledger.db'), str(Path(tmp)/'receiver.db')).openapi()
(root/'openapi.yaml').write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding='utf-8')
