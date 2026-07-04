import os
from pathlib import Path

# Base directories
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

# Ensure data directory exists
DATA_DIR.mkdir(parents=True, exist_ok=True)

# File paths
DB_PATH = DATA_DIR / "mediguard_data.enc"
KEY_PATH = BASE_DIR / ".mediguard.key"

# Gemini config
GEMINI_MODEL = "gemini-2.5-flash"
API_KEY = os.getenv("GEMINI_API_KEY")

# Check and warn if API key is not set
if not API_KEY:
    import sys
    # Note: We will prompt user or read it dynamically if needed in CLI
    pass
