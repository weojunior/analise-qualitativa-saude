"""Configuração do pytest: põe a raiz do repositório no caminho de importação.

O pacote labiialex_pipeline e os scripts run_*.py ficam na raiz do repositório.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
