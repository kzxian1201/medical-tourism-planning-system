# ai_service/src/agentic/logger/__init__.py
import logging
import os
import sys
from datetime import datetime

from ..env import PROJECT_ROOT

# Resolve the log folder from this file's location rather than walking up for
# a .git folder. The old approach picked the wrong root whenever Python was
# installed under another git repository.
LOG_DIR_PATH = PROJECT_ROOT / "log"
LOG_DIR_PATH.mkdir(parents=True, exist_ok=True)

LOG_FILE_NAME = f"{datetime.now().strftime('%m_%d_%Y_%H_%M_%S')}.log"
LOG_FILE_FULL_PATH = LOG_DIR_PATH / LOG_FILE_NAME

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

# DEBUG on the root logger also turns on urllib3/httpx wire logs, which is
# mostly noise. Override with GOCARE_LOG_LEVEL=DEBUG when needed.
_level_name = os.getenv("GOCARE_LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    format="[ %(asctime)s ] %(name)s - %(levelname)s - %(message)s",
    level=getattr(logging, _level_name, logging.INFO),
    handlers=[
        logging.FileHandler(LOG_FILE_FULL_PATH, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)

logging.info(f"Logging configured. Log file: {LOG_FILE_FULL_PATH}")
