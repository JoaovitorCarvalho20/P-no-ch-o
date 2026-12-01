"""`python -m app.panel` sobe o Streamlit com a configuração de .streamlit/config.toml."""

import os
import sys
from pathlib import Path

from streamlit.web import cli

RAIZ = Path(__file__).resolve().parents[2]

if __name__ == "__main__":
    os.chdir(RAIZ)  # o Streamlit lê .streamlit/config.toml do diretório atual
    sys.argv = ["streamlit", "run", str(RAIZ / "app" / "panel" / "app.py"), *sys.argv[1:]]
    sys.exit(cli.main())
