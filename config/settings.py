import os
from datetime import timedelta
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Settings:
    # Signal Source Configuration
    SIGNAL_SOURCE = os.getenv("SIGNAL_SOURCE", "websocket").lower()  # "api", "telegram", or "websocket"
    
    # API Settings
    SIGNAL_API_URL = os.getenv("SIGNAL_API_URL", "https://api.sporting.services/v1/arbs")
    API_PROVIDER = os.getenv("API_PROVIDER", "custom").lower()  # "oddsjam", "betburger", "rebelbetting", "theoddsapi", "custom"
    API_POLLING_INTERVAL = int(os.getenv("API_POLLING_INTERVAL", 10))  # seconds
    API_TIMEOUT = 30
    
    # WebSocket Settings
    WEBSOCKET_URL = os.getenv("WEBSOCKET_URL", "")  # e.g., wss://example.com/signals
    WEBSOCKET_RECONNECT_DELAY = int(os.getenv("WEBSOCKET_RECONNECT_DELAY", 5))  # seconds
    WEBSOCKET_MAX_RECONNECT_ATTEMPTS = int(os.getenv("WEBSOCKET_MAX_RECONNECT_ATTEMPTS", 10))
    
    # Betting Settings
    MAX_STAKE = float(os.getenv("MAX_STAKE", 100.0))
    MIN_ARB_PERCENT = float(os.getenv("MIN_ARB_PERCENT", 1.02))
    MAX_ARB_PERCENT = float(os.getenv("MAX_ARB_PERCENT", 1.10))
    
    # Browser Automation
    HEADLESS = os.getenv("HEADLESS", "True").lower() == "true"
    BROWSER_TIMEOUT = 30
    IMPLICIT_WAIT = 10
    
    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    
    # Webhook Settings
    WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")
    WEBHOOK_ENABLED = os.getenv("WEBHOOK_ENABLED", "True").lower() == "true"
    
    # Retry Settings
    MAX_RETRIES = 3
    RETRY_DELAY = 2
    
    # Paths
    LOG_DIR = "logs"
    SCREENSHOT_DIR = "screenshots"

settings = Settings()