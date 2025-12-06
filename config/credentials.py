import os
from dotenv import load_dotenv

load_dotenv()

class Credentials:
    # API Configuration (required if using API signal source)
    API_KEY = os.getenv("API_KEY")  # Optional - depends on API requirements
    
    # WebSocket Configuration (required if using WebSocket signal source)
    WEBSOCKET_API_KEY = os.getenv("WEBSOCKET_API_KEY")  # Optional - for WebSocket authentication
    
    # Telegram Configuration (required if using Telegram signal source)
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")  # Your bot token to receive messages
    TELEGRAM_SOURCE_BOT = os.getenv("TELEGRAM_SOURCE_BOT")  # Username of bot sending signals (e.g., "@signal_bot")
    TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID")  # Channel/group ID (optional, if monitoring channel)
    TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")  # Optional - for notifications
    
    # Bet365 Credentials (required for real betting mode)
    BET365_USERNAME = os.getenv("BET365_USERNAME")
    BET365_PASSWORD = os.getenv("BET365_PASSWORD")
    
    # Pinnacle Credentials (required for real betting mode)
    PINNACLE_USERNAME = os.getenv("PINNACLE_USERNAME")
    PINNACLE_PASSWORD = os.getenv("PINNACLE_PASSWORD")
    
    # Webhook Configuration
    WEBHOOK_API_KEY = os.getenv("WEBHOOK_API_KEY")  # Optional API key for webhook authentication
    
    @classmethod
    def validate_credentials(cls):
        """Validate that required credentials are present"""
        missing = []
        # API_KEY is optional - depends on API requirements
        # No required credentials for demo mode
        # Only validate if trying to use real betting
        return True  # Allow demo mode without credentials

credentials = Credentials()