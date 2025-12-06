"""
Quick setup script to verify environment and create .env file
"""
import os
import sys

def main():
    print("="*60)
    print("ARBITRAGE BOT - ENVIRONMENT SETUP")
    print("="*60)
    print()
    
    # Check if .env exists
    if os.path.exists('.env'):
        print("✓ .env file found")
        print()
        print("Current .env contents:")
        print("-"*60)
        with open('.env', 'r') as f:
            for line in f:
                if line.strip() and not line.startswith('#'):
                    print(f"  {line.rstrip()}")
        print("-"*60)
        print()
        
        # Check SIGNAL_SOURCE
        signal_source = None
        with open('.env', 'r') as f:
            for line in f:
                if line.startswith('SIGNAL_SOURCE='):
                    signal_source = line.split('=', 1)[1].strip()
                    break
        
        if signal_source:
            print(f"Current SIGNAL_SOURCE: {signal_source}")
            if signal_source.lower() != 'websocket':
                print()
                print("⚠ WARNING: SIGNAL_SOURCE is not set to 'websocket'")
                print()
                response = input("Would you like to change it to 'websocket'? (y/n): ")
                if response.lower() == 'y':
                    update_env_file()
                    print("✓ Updated SIGNAL_SOURCE to 'websocket'")
        else:
            print("⚠ WARNING: SIGNAL_SOURCE not found in .env")
            print()
            response = input("Would you like to add SIGNAL_SOURCE=websocket? (y/n): ")
            if response.lower() == 'y':
                with open('.env', 'a') as f:
                    f.write('\nSIGNAL_SOURCE=websocket\n')
                print("✓ Added SIGNAL_SOURCE=websocket")
    else:
        print("✗ .env file not found")
        print()
        response = input("Would you like to create a new .env file? (y/n): ")
        if response.lower() == 'y':
            create_env_file()
            print("✓ Created .env file")
    
    print()
    print("="*60)
    print("CHECKING DEPENDENCIES")
    print("="*60)
    print()
    
    # Check dependencies
    try:
        import websockets
        print("✓ websockets library installed")
    except ImportError:
        print("✗ websockets library NOT installed")
        print("  Install with: pip install websockets")
        print()
    
    try:
        import selenium
        print("✓ selenium library installed")
    except ImportError:
        print("✗ selenium library NOT installed")
        print("  Install with: pip install selenium")
    
    try:
        import requests
        print("✓ requests library installed")
    except ImportError:
        print("✗ requests library NOT installed")
        print("  Install with: pip install requests")
    
    try:
        from dotenv import load_dotenv
        print("✓ python-dotenv library installed")
    except ImportError:
        print("✗ python-dotenv library NOT installed")
        print("  Install with: pip install python-dotenv")
    
    print()
    print("="*60)
    print("SETUP COMPLETE")
    print("="*60)
    print()
    print("Next steps:")
    print("1. Make sure all dependencies are installed: pip install -r requirements.txt")
    print("2. Verify SIGNAL_SOURCE=websocket in your .env file")
    print("3. Run the bot: python main.py")
    print()

def update_env_file():
    """Update SIGNAL_SOURCE in existing .env file"""
    with open('.env', 'r') as f:
        lines = f.readlines()
    
    updated = False
    with open('.env', 'w') as f:
        for line in lines:
            if line.startswith('SIGNAL_SOURCE='):
                f.write('SIGNAL_SOURCE=websocket\n')
                updated = True
            else:
                f.write(line)
        
        if not updated:
            f.write('\nSIGNAL_SOURCE=websocket\n')

def create_env_file():
    """Create new .env file with default settings"""
    content = """# ===== SIGNAL SOURCE =====
# Options: websocket, api, telegram
SIGNAL_SOURCE=websocket
WEBSOCKET_URL=wss://pulpy-brittani-senatorially.ngrok-free.dev

# Optional: If authentication is required
WEBSOCKET_API_KEY=

# ===== BETTING SETTINGS =====
MAX_STAKE=100.0
MIN_ARB_PERCENT=1.02
MAX_ARB_PERCENT=1.10

# ===== BOOKMAKER CREDENTIALS (Leave empty for demo mode) =====
BET365_USERNAME=
BET365_PASSWORD=
PINNACLE_USERNAME=
PINNACLE_PASSWORD=

# ===== OPTIONAL: WEBHOOK NOTIFICATIONS =====
WEBHOOK_URL=
WEBHOOK_API_KEY=

# ===== BROWSER SETTINGS =====
HEADLESS=True
LOG_LEVEL=INFO
"""
    with open('.env', 'w') as f:
        f.write(content)

if __name__ == "__main__":
    main()





