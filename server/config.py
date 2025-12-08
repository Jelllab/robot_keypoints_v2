"""
Go2 Animation Platform - Configuration
"""

import os
from pathlib import Path

# Base paths
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data" / "go2_animations"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Server settings
VISER_PORT = 8080
API_PORT = 8081
HOST = "0.0.0.0"  # Listen on all interfaces for external access

# Authentication
# Simple password for accessing the platform
ACCESS_PASSWORD = os.environ.get("GO2_ACCESS_PASSWORD", "go2animation2024")

# Admin password for management page
ADMIN_PASSWORD = os.environ.get("GO2_ADMIN_PASSWORD", "admin2024")

# Upload limits
MAX_UPLOAD_SIZE_MB = 10
MAX_FILENAME_LENGTH = 100

# Session settings
SESSION_SECRET = os.environ.get("GO2_SESSION_SECRET", "your-secret-key-change-in-production")

# Logging
LOG_FILE = BASE_DIR / "server" / "server.log"

