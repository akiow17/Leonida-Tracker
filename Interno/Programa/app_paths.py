"""Caminhos compartilhados, independentes do diretorio de trabalho."""
from pathlib import Path
INTERNAL = Path(__file__).resolve().parent.parent
INSTALL = INTERNAL.parent
BASE = INTERNAL / 'Base'
WEB = INTERNAL / 'Mapa'
USER_DATA = INSTALL / 'Dados'
REPORTS = USER_DATA / 'Diagnosticos'
