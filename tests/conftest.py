"""Put the project's modules on the import path for the tests.

The eda/ scripts import each other by bare module name, so tests do the same.
agent.py sits in the repository root, which is on the path under
`python -m pytest` but not under the bare `pytest` command that CI runs.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

for path in (ROOT, os.path.join(ROOT, "eda")):
    if path not in sys.path:
        sys.path.insert(0, path)
