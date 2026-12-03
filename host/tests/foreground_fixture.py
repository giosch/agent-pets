"""Run the real foreground CLI with hardware ownership disabled for acceptance tests."""
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

entry = sys.argv.pop(1)
if entry.endswith('.py'):
    sys.path.insert(0, str(Path(entry).resolve().parent))
with patch('agent_pets_habitat.companion.Companion') as factory:
    factory.return_value.snapshot.return_value = {}
    factory.return_value.saved = {}
    if entry.endswith('.py'):
        runpy.run_path(entry, run_name='__main__')
    else:
        runpy.run_module(entry, run_name='__main__')
