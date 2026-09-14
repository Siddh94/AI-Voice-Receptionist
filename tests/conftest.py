import sys
from pathlib import Path

# Add standalone repo root to sys.path so tests can import brain, storage, worker, api
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
