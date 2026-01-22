"""
Configuration for Novel Translator Service
Optimized for AMD AI Max 395 with 128GB RAM
"""
import os
from pathlib import Path

# Base paths
BASE_DIR = Path(__file__).parent
CHECKPOINT_DIR = BASE_DIR / "checkpoints"
CHECKPOINT_DIR.mkdir(exist_ok=True)

# Server configuration
SERVER_HOST = "0.0.0.0"  # Listen on all interfaces for local network access
SERVER_PORT = 5000
SECRET_KEY = os.urandom(32).hex()  # Generate fresh secret on each start

# LLM Backend Configuration
LLM_API_HOST = "localhost"
LLM_API_PORT = 5001
# This will be dynamically updated if LLM_API_PORT changes
LLM_API_URL = f"http://{LLM_API_HOST}:{LLM_API_PORT}/v1/chat/completions"


# Authentication
AUTH_TOKEN_EXPIRY = 3600 * 24  # 24 hours
MAX_SESSIONS = 5  # Maximum concurrent authenticated sessions

# Translation quality settings
TRANSLATION_CONFIG = {

    # Temperature for translation (lower = more deterministic)
    "temperature": 0.3,
    
    # Top-p sampling
    "top_p": 0.9,
    
    # Repetition penalty to avoid loops
    "repeat_penalty": 1.1,
    
    # Maximum tokens per translation request
    "max_tokens": 2048,
    
    # Quality check thresholds
    "min_length_ratio": 0.4,  # Chinese should be at least 40% of source length
    "max_length_ratio": 1.5,  # Chinese should not exceed 150% of source length
    
    # Maximum retry attempts for failed quality checks
    "max_retries": 3,
    
    # Context window for paragraph context (previous paragraphs to include)
    "context_paragraphs": 3,
}

# Pixiv extractor settings
PIXIV_CONFIG = {
    # Browser settings for Playwright
    "headless": True,
    "timeout": 30000,  # 30 seconds
    
    # Rate limiting to be respectful to Pixiv
    "request_delay": 1.0,  # seconds between requests
    
    # Maximum pages to extract (for multi-page novels)
    "max_pages": 100,

    # Pixiv Cookies (Required for R-18/R-18G novels)
    # Loaded from secrets.py
    "cookies": []
}

# Try to load secrets
try:
    import app_secrets as my_secrets
    if hasattr(my_secrets, 'PIXIV_PHPSESSID') and my_secrets.PIXIV_PHPSESSID and my_secrets.PIXIV_PHPSESSID != "YOUR_PHPSESSID_HERE":
        PIXIV_CONFIG["cookies"] = [
            {
                "name": "PHPSESSID",
                "value": my_secrets.PIXIV_PHPSESSID,
                "domain": ".pixiv.net",
                "path": "/"
            }
        ]
except ImportError:
    pass  # app_secrets.py not found, will use guest access (limitations apply)

# Task queue settings

TASK_CONFIG = {
    # Maximum concurrent translation tasks
    "max_concurrent_tasks": 1,  # One task at a time for quality
    
    # Task timeout (for very long novels)
    "task_timeout": 3600 * 6,  # 6 hours
    
    # Checkpoint save interval (paragraphs)
    "checkpoint_interval": 5,
    
    # How long to keep completed tasks (seconds)
    "completed_task_retention": 3600 * 24,  # 24 hours
}

# Logging
LOG_CONFIG = {
    "level": "INFO",
    "format": "%(asctime)s.%(msecs)03d - %(name)s - %(levelname)s - %(message)s",
    "datefmt": "%H:%M:%S"
}
