# Arbitrage Bot Setup Guide

## Quick Start with WebSocket (Recommended)

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

Create a `.env` file in the project root:

```env
# ===== SIGNAL SOURCE =====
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
```

### 3. Run in Demo Mode (No Real Bets)

**Important**: Leave bookmaker credentials empty to test without placing real bets.

```bash
python main.py
```

You should see:
```
INFO - Using WebSocket signal provider: wss://...
INFO - WebSocket connected successfully
INFO - DEMO: Processing arbitrage: ...
```

### 4. Switch to Real Mode (When Ready)

**Warning**: Only after thorough testing in demo mode!

1. Add real Bet365 and Pinnacle credentials to `.env`
2. Restart the bot
3. Monitor logs carefully for the first few bets

---

## Signal Sources

The bot supports 3 signal sources (configured via `SIGNAL_SOURCE` in `.env`):

### WebSocket (Recommended) ⭐
- **Real-time** signal delivery
- **Low latency** - crucial for arbitrage
- Includes stake information
- Professional API integration

```env
SIGNAL_SOURCE=websocket
WEBSOCKET_URL=wss://your-websocket-endpoint
```

### API Polling
- Polls HTTP API at regular intervals
- Supports multiple providers (OddsJam, BetBurger, etc.)

```env
SIGNAL_SOURCE=api
SIGNAL_API_URL=https://api.example.com/arbs
API_PROVIDER=custom
API_POLLING_INTERVAL=10
```

### Telegram (Legacy)
- Receives signals from Telegram bot
- Higher latency, not recommended

```env
SIGNAL_SOURCE=telegram
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_SOURCE_BOT=@signal_bot_username
```

---

## Expected Signal Format (WebSocket)

The WebSocket should send JSON messages in this format:

```json
{
  "type": "signal",
  "data": {
    "event_name": "Team A vs Team B",
    "sport": "Soccer",
    "market_type": "Match Odds",
    "bet365_odds": 2.10,
    "pinnacle_odds": 1.95,
    "bet365_selection": "Home",
    "pinnacle_selection": "Away",
    "bet365_stake": 100.0,
    "pinnacle_stake": 107.69,
    "arb_percentage": 2.5,
    "event_time": "2025-12-01T15:00:00",
    "bet365_url": "https://bet365.com/event/123",
    "pinnacle_url": "https://pinnacle.com/event/456"
  }
}
```

Alternative formats are also supported (see `websocket_signal_provider.py` for details).

---

## Features

✅ **Multiple Signal Sources**: WebSocket, API, Telegram  
✅ **Demo Mode**: Test without real money  
✅ **Automatic Bet Placement**: Bet365 & Pinnacle  
✅ **Odds Verification**: Confirms odds before betting  
✅ **Market Navigation**: Finds correct markets automatically  
✅ **Error Handling**: Retries, suspended markets, odds drift  
✅ **Partial Bet Protection**: Handles failed second bets  
✅ **Rate Limiting**: Adaptive throttling to avoid bans  
✅ **Bet Tracking**: Full P/L reporting and history  
✅ **Webhook Notifications**: Real-time bet alerts  
✅ **Daily Summaries**: Performance reports  
✅ **Headless Mode**: Run on servers without GUI  

---

## Monitoring

### Logs
- Location: `logs/arbitrage_bot.log`
- Real-time: Watch the console output

### Bet History
- Location: `data/bet_history.json`
- Contains all executed arbitrages with IDs

### Screenshots
- Location: `screenshots/`
- Automatic capture on errors

---

## Troubleshooting

### WebSocket not connecting
1. Check `WEBSOCKET_URL` is correct
2. Verify server is running (ask Felipe)
3. Check logs for connection errors

### No signals received
1. Verify WebSocket connection is active
2. Check server is sending signals
3. Look for parsing errors in logs

### Browser errors
1. Install Chrome/Chromium
2. Update ChromeDriver: `pip install --upgrade webdriver-manager`
3. Try `HEADLESS=False` for debugging

### Demo mode not working
1. Ensure bookmaker credentials are empty in `.env`
2. Check logs for "DEMO: Processing arbitrage"

---

## Support

For issues, check:
1. Logs in `logs/arbitrage_bot.log`
2. Console output
3. Screenshot folder for visual debugging

Contact your signal provider (Felipe Costa) for:
- WebSocket connectivity issues
- Signal format questions
- Authentication problems

