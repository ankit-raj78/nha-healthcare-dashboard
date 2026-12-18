"""The eda/ scripts import each other by bare module name, so tests do the same."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eda")
)
