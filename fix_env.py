"""
Quick fix script - adds WEBSOCKET_URL to your .env file
"""
import os

def main():
    print("Fixing .env file...")
    print()
    
    websocket_url = "wss://pulpy-brittani-senatorially.ngrok-free.dev"
    
    if not os.path.exists('.env'):
        print("Creating new .env file...")
        create_full_env(websocket_url)
    else:
        print("Updating existing .env file...")
        update_env(websocket_url)
    
    print()
    print("✓ .env file updated successfully!")
    print()
    print("Your .env now contains:")
    print("-"*60)
    with open('.env', 'r') as f:
        print(f.read())
    print("-"*60)
    print()
    print("Now run: python main.py")

def update_env(websocket_url):
    """Update or add WEBSOCKET_URL to existing .env"""
    with open('.env', 'r') as f:
        lines = f.readlines()
    
    has_websocket_url = False
    has_signal_source = False
    
    with open('.env', 'w') as f:
        for line in lines:
            if line.startswith('WEBSOCKET_URL='):
                f.write(f'WEBSOCKET_URL={websocket_url}\n')
                has_websocket_url = True
            elif line.startswith('SIGNAL_SOURCE='):
                f.write('SIGNAL_SOURCE=websocket\n')
                has_signal_source = True
            else:
                f.write(line)
        
        # Add missing values
        if not has_signal_source:
            f.write('\nSIGNAL_SOURCE=websocket\n')
        if not has_websocket_url:
            f.write(f'WEBSOCKET_URL={websocket_url}\n')
        
        # Add other defaults if file is very basic
        if len(lines) < 5:
            f.write('\n# Betting Settings\n')
            f.write('MAX_STAKE=100.0\n')
            f.write('MIN_ARB_PERCENT=1.02\n')
            f.write('MAX_ARB_PERCENT=1.10\n')
            f.write('\n# Bookmaker Credentials (empty = demo mode)\n')
            f.write('BET365_USERNAME=\n')
            f.write('BET365_PASSWORD=\n')
            f.write('PINNACLE_USERNAME=\n')
            f.write('PINNACLE_PASSWORD=\n')
            f.write('\n# Browser Settings\n')
            f.write('HEADLESS=True\n')
            f.write('LOG_LEVEL=INFO\n')

def create_full_env(websocket_url):
    """Create complete .env file"""
    content = f"""# ===== SIGNAL SOURCE =====
SIGNAL_SOURCE=websocket
WEBSOCKET_URL={websocket_url}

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





