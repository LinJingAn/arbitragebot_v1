import logging
import time
import json
from datetime import datetime
from typing import List, Dict, Optional

from config.settings import settings
from config.credentials import credentials
from core.arbitrage_engine import ArbitrageEngine, ArbitrageOpportunity
from automation.bet365_automation import Bet365Automation
from api.api_signal_provider import APISignalProvider
from utils.logger import setup_logging
from utils.webhook_notifier import WebhookNotifier, BetRecord, ArbitrageRecord
from utils.bet_tracker import BetTracker
from utils.error_handler import ErrorHandler, ErrorSeverity

# Optional import for Telegram signal provider
try:
    from api.telegram_signal_provider import TelegramSignalProvider
    TELEGRAM_AVAILABLE = True
except ImportError:
    TELEGRAM_AVAILABLE = False
    TelegramSignalProvider = None

# Optional import for WebSocket signal provider
try:
    from api.websocket_signal_provider import WebSocketSignalProvider
    WEBSOCKET_AVAILABLE = True
except ImportError:
    WEBSOCKET_AVAILABLE = False
    WebSocketSignalProvider = None

# Optional import for Pinnacle
try:
    from automation.pinnacle_automation import PinnacleAutomation
    PINNACLE_AVAILABLE = True
except ImportError:
    PinnacleAutomation = None
    PINNACLE_AVAILABLE = False

class ArbitrageBot:
    def __init__(self):
        setup_logging()
        self.logger = logging.getLogger(__name__)
        
        self.logger.info("=" * 80)
        self.logger.info("ARBITRAGE BOT INITIALIZATION STARTED")
        self.logger.info("=" * 80)
        
        # Initialize arbitrage engine
        self.logger.info("Step 1/6: Initializing Arbitrage Engine")
        self.arbitrage_engine = ArbitrageEngine(
            min_arb_percent=settings.MIN_ARB_PERCENT,
            max_stake=settings.MAX_STAKE
        )
        self.logger.info(f"  - Minimum arbitrage percentage: {settings.MIN_ARB_PERCENT}%")
        self.logger.info(f"  - Maximum stake per bet: ${settings.MAX_STAKE}")
        
        # Initialize signal provider based on configuration
        self.logger.info("Step 2/6: Initializing Signal Provider")
        signal_source = settings.SIGNAL_SOURCE.lower()
        self.logger.info(f"  - Selected signal source: {signal_source.upper()}")
        
        if signal_source == "websocket":
            # WebSocket signal provider (real-time)
            if not WEBSOCKET_AVAILABLE:
                raise ImportError("websockets library is required for WebSocket signals. Install with: pip install websockets")
            if not settings.WEBSOCKET_URL:
                raise ValueError("WEBSOCKET_URL is required when using WebSocket signal source")
            
            ws_api_key = getattr(credentials, 'WEBSOCKET_API_KEY', None)
            self.signal_provider = WebSocketSignalProvider(
                wss_url=settings.WEBSOCKET_URL,
                api_key=ws_api_key,
                reconnect_delay=settings.WEBSOCKET_RECONNECT_DELAY,
                max_reconnect_attempts=settings.WEBSOCKET_MAX_RECONNECT_ATTEMPTS
            )
            self.logger.info(f"  - WebSocket URL: {settings.WEBSOCKET_URL}")
            self.logger.info(f"  - Reconnect delay: {settings.WEBSOCKET_RECONNECT_DELAY}s")
            self.logger.info(f"  - Max reconnect attempts: {settings.WEBSOCKET_MAX_RECONNECT_ATTEMPTS}")
        
        elif signal_source == "telegram":
            # Telegram signal provider
            if not TELEGRAM_AVAILABLE:
                raise ImportError("python-telegram-bot is required for Telegram signals. Install with: pip install python-telegram-bot")
            if not credentials.TELEGRAM_BOT_TOKEN:
                raise ValueError("TELEGRAM_BOT_TOKEN is required when using Telegram signal source")
            
            self.signal_provider = TelegramSignalProvider(
                bot_token=credentials.TELEGRAM_BOT_TOKEN,
                source_username=credentials.TELEGRAM_SOURCE_BOT,
                channel_id=credentials.TELEGRAM_CHANNEL_ID
            )
            self.logger.info(f"  - Telegram bot configured")
            self.logger.info(f"  - Source bot: {credentials.TELEGRAM_SOURCE_BOT}")
            self.logger.info(f"  - Channel ID: {credentials.TELEGRAM_CHANNEL_ID}")
        
        else:  # Default to API
            # API polling signal provider
            api_key = getattr(credentials, 'API_KEY', None)
            self.signal_provider = APISignalProvider(
                api_url=settings.SIGNAL_API_URL,
                api_key=api_key,
                polling_interval=settings.API_POLLING_INTERVAL,
                provider=settings.API_PROVIDER
            )
            self.logger.info(f"  - API Provider: {settings.API_PROVIDER}")
            self.logger.info(f"  - API URL: {settings.SIGNAL_API_URL}")
            self.logger.info(f"  - Polling interval: {settings.API_POLLING_INTERVAL}s")
        
        # Initialize betting clients (optional for now)
        self.logger.info("Step 3/6: Initializing Betting Clients")
        self.bet365 = None
        self.pinnacle = None
        self.demo_mode = True
        
        # Initialize real betting if credentials provided
        if credentials.BET365_USERNAME and credentials.BET365_PASSWORD:
            self.logger.info("  - Bet365 credentials found - initializing client")
            try:
                self.bet365 = Bet365Automation(
                    username=credentials.BET365_USERNAME,
                    password=credentials.BET365_PASSWORD
                )
                self.demo_mode = False
                self.logger.info("  - Bet365 client initialized - REAL BETTING MODE ENABLED")
            except Exception as e:
                self.logger.warning(f"  - Failed to initialize Bet365: {e}")
                self.logger.info("  - Switching to DEMO MODE")
                self.demo_mode = True
        else:
            self.logger.info("  - No Bet365 credentials - running in DEMO MODE")
        
        # Initialize Pinnacle if available
        if PINNACLE_AVAILABLE and credentials.PINNACLE_USERNAME and credentials.PINNACLE_PASSWORD:
            self.logger.info("  - Pinnacle credentials found - initializing client")
            try:
                self.pinnacle = PinnacleAutomation(
                    username=credentials.PINNACLE_USERNAME,
                    password=credentials.PINNACLE_PASSWORD
        )
                self.logger.info("  - Pinnacle client initialized successfully")
            except Exception as e:
                self.logger.warning(f"  - Failed to initialize Pinnacle: {e}")
        else:
            self.logger.info("  - No Pinnacle credentials - Pinnacle betting disabled")
        
        self.is_running = False
        self.placed_bets = []
        self.processed_signals = set()
        
        # Initialize webhook notifier if URL provided
        self.logger.info("Step 4/6: Initializing Webhook Notifications")
        self.webhook = None
        if settings.WEBHOOK_URL:
            self.logger.info(f"  - Webhook URL: {settings.WEBHOOK_URL}")
            webhook_api_key = getattr(credentials, 'WEBHOOK_API_KEY', None)
            self.webhook = WebhookNotifier(settings.WEBHOOK_URL, webhook_api_key)
            self.logger.info("  - Testing webhook connection...")
            if self.webhook.test_webhook():
                self.logger.info("  - Webhook test SUCCESS - notifications enabled")
            else:
                self.logger.warning("  - Webhook test FAILED - notifications may not work")
        else:
            self.logger.info("  - No webhook URL configured - notifications disabled")
        
        # Initialize bet tracker
        self.logger.info("Step 5/6: Initializing Bet Tracker")
        self.bet_tracker = BetTracker()
        self.logger.info("  - Bet tracker initialized - tracking to bet_history.json")
        
        # Initialize error handler
        self.logger.info("Step 6/6: Initializing Error Handler")
        self.error_handler = ErrorHandler()
        self.logger.info("  - Error handler initialized with retry logic")
        
        # Track last daily summary sent
        self.last_summary_date = None
        
        self.logger.info("=" * 80)
        self.logger.info("ARBITRAGE BOT INITIALIZATION COMPLETED SUCCESSFULLY")
        self.logger.info("=" * 80)
    
    
    def _process_signal(self, signal: Dict):
        """Process a parsed signal from API"""
        try:
            # Create unique signal ID to avoid duplicates
            signal_id = f"{signal.get('event_name')}_{signal.get('bet365_odds')}_{signal.get('pinnacle_odds')}_{signal.get('timestamp', '')}"
            
            if signal_id in self.processed_signals:
                self.logger.debug(f"Skipping duplicate signal: {signal.get('event_name')}")
                return
            
            self.processed_signals.add(signal_id)
            self.logger.info("-" * 80)
            self.logger.info(f"NEW SIGNAL RECEIVED: {signal.get('event_name')}")
            self.logger.info(f"  - Sport: {signal.get('sport', 'Unknown')}")
            self.logger.info(f"  - Market: {signal.get('market_type', 'Unknown')}")
            self.logger.info(f"  - Bet365 Odds: {signal.get('bet365_odds')}")
            self.logger.info(f"  - Pinnacle Odds: {signal.get('pinnacle_odds')}")
            self.logger.info(f"  - Event Time: {signal.get('event_time', 'Unknown')}")
            
            # Process the signal
            self.logger.info("Step 1/3: Calculating Arbitrage Opportunities")
            opportunities = self.arbitrage_engine.find_arbitrage_opportunities([signal])
            
            if not opportunities:
                self.logger.info("  - No valid arbitrage opportunities found")
                return
            
            for opportunity in opportunities:
                self.logger.info("Step 2/3: Validating Opportunity")
                if self.arbitrage_engine.validate_opportunity(opportunity):
                    self.logger.info("  - Opportunity validation: PASSED")
                    self.logger.info("Step 3/3: Executing Arbitrage")
                    if self.demo_mode:
                        self._demo_execute_arbitrage(opportunity)
                    else:
                        self._execute_arbitrage(opportunity)
                else:
                    self.logger.info("  - Opportunity validation: FAILED")
                    
        except Exception as e:
            self.logger.error(f"ERROR processing signal: {e}", exc_info=True)
    
    def start(self):
        """Start the arbitrage bot"""
        try:
            self.logger.info("\n" + "=" * 80)
            self.logger.info("STARTING ARBITRAGE BOT")
            self.logger.info("=" * 80)
            
            signal_source = settings.SIGNAL_SOURCE.lower()
            if signal_source == "telegram":
                self.logger.info("Mode: TELEGRAM SIGNALS")
            elif signal_source == "websocket":
                self.logger.info("Mode: WEBSOCKET REAL-TIME SIGNALS")
            else:
                self.logger.info("Mode: API POLLING SIGNALS")
            
            self.logger.info(f"Betting Mode: {'REAL BETTING' if not self.demo_mode else 'DEMO MODE'}")
            
            self.logger.info("Validating credentials...")
            credentials.validate_credentials()
            self.logger.info("  - Credentials validation: PASSED")
            
            self.is_running = True
            
            # Start Telegram listener if using Telegram
            if signal_source == "telegram" and isinstance(self.signal_provider, TelegramSignalProvider):
                self.signal_provider.start_listening()
            
            # Initialize betting connections if in real mode
            if not self.demo_mode and self.bet365:
                self.logger.info("Logging into Bet365...")
                if not self.bet365.login():
                    self.logger.error("  - Bet365 login: FAILED - switching to demo mode")
                    self.demo_mode = True
                else:
                    self.logger.info("  - Bet365 login: SUCCESS")
            
            if not self.demo_mode and self.pinnacle:
                self.logger.info("Logging into Pinnacle...")
                if not self.pinnacle.login():
                    self.logger.warning("  - Pinnacle login: FAILED - continuing without Pinnacle")
                else:
                    self.logger.info("  - Pinnacle login: SUCCESS")
            
            # Start main polling loop
            self.logger.info("=" * 80)
            self.logger.info("BOT IS NOW RUNNING - Waiting for signals...")
            self.logger.info("=" * 80)
            self._run_main_loop()
            return True
            
        except Exception as e:
            self.logger.error(f"CRITICAL ERROR - Failed to start bot: {e}", exc_info=True)
            return False
    
    def _check_and_send_daily_summary(self):
        """Check if we need to send daily summary"""
        today = datetime.now().strftime('%Y-%m-%d')
        
        if self.last_summary_date != today:
            # Send daily summary for yesterday if we have data
            if self.last_summary_date:
                yesterday = datetime.now() - timedelta(days=1)
                summary = self.bet_tracker.get_daily_summary(yesterday)
                
                self.logger.info(f"Sending daily summary for {summary.date}")
                if self.webhook:
                    self.webhook.send_daily_summary(summary)
            
            self.last_summary_date = today
    
    def _run_main_loop(self):
        """Main execution loop - processes signals from configured source"""
        signal_source = settings.SIGNAL_SOURCE.lower()
        
        # Track iterations for periodic tasks
        iteration_count = 0
        
        if signal_source == "telegram":
            self.logger.info("Listening for Telegram signals...")
            self.logger.info("Press Ctrl+C to stop the bot")
            # For Telegram, signals are processed in real-time via message handler
            # Just keep the loop alive
            try:
                while self.is_running:
                    # Check for new signals periodically
                    signals = self.signal_provider.get_arbitrage_signals()
                    if signals:
                        self.logger.info(f"Received {len(signals)} signal(s) from Telegram")
                        for signal in signals:
                            self._process_signal(signal)
                    
                    # Periodic tasks every 100 iterations (~100 seconds)
                    iteration_count += 1
                    if iteration_count % 100 == 0:
                        self._check_and_send_daily_summary()
                        
                        # Send heartbeat
                        if self.webhook:
                            self.webhook.send_heartbeat()
                    
                    time.sleep(1)  # Small delay to avoid busy waiting
            except KeyboardInterrupt:
                self.logger.info("Received interrupt signal")
        else:
            # API polling mode
            self.logger.info(f"Polling API every {settings.API_POLLING_INTERVAL} seconds...")
            self.logger.info("Press Ctrl+C to stop the bot")
            try:
                while self.is_running:
                    try:
                        # Poll API for signals
                        self.logger.debug(f"Polling API at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                        signals = self.signal_provider.get_arbitrage_signals()
                        
                        if signals:
                            self.logger.info(f"Received {len(signals)} signal(s) from API")
                            
                            # Process each signal
                            for signal in signals:
                                self._process_signal(signal)
                        else:
                            self.logger.debug("No new signals from API")
                        
                        # Periodic tasks
                        iteration_count += 1
                        if iteration_count % 10 == 0:  # Every 10 API polls
                            self._check_and_send_daily_summary()
                            
                            # Send heartbeat
                            if self.webhook:
                                self.webhook.send_heartbeat()
                        
                        # Wait for polling interval
                        time.sleep(settings.API_POLLING_INTERVAL)
                
                    except KeyboardInterrupt:
                        raise
                    except Exception as e:
                        severity = self.error_handler.handle_error(e, "API polling loop")
                        if self.error_handler.should_stop_bot(e):
                            raise
                        time.sleep(settings.API_POLLING_INTERVAL)  # Wait before retrying
                    
            except KeyboardInterrupt:
                self.logger.info("Received interrupt signal")
            except Exception as e:
                self.logger.error(f"Error in main loop: {e}")
    
    def _demo_execute_arbitrage(self, opportunity: ArbitrageOpportunity):
        """Demo mode - process arbitrage without placing real bets"""
        try:
            self.logger.info("=" * 80)
            self.logger.info("DEMO MODE - PROCESSING ARBITRAGE (NO REAL BETS)")
            self.logger.info("=" * 80)
            
            # Calculate expected profit
            expected_profit = opportunity.expected_profit
            
            # Log the opportunity
            self.logger.info(f"Event: {opportunity.event_name}")
            self.logger.info(f"Sport: {opportunity.sport}")
            self.logger.info(f"Market: {opportunity.market_type}")
            self.logger.info("")
            self.logger.info("BET 1 - BET365:")
            self.logger.info(f"  - Odds: {opportunity.bet365_odds}")
            self.logger.info(f"  - Stake: ${opportunity.stake_bet365:.2f}")
            self.logger.info(f"  - Potential Return: ${opportunity.stake_bet365 * opportunity.bet365_odds:.2f}")
            self.logger.info("")
            self.logger.info("BET 2 - PINNACLE:")
            self.logger.info(f"  - Odds: {opportunity.pinnacle_odds}")
            self.logger.info(f"  - Stake: ${opportunity.stake_pinnacle:.2f}")
            self.logger.info(f"  - Potential Return: ${opportunity.stake_pinnacle * opportunity.pinnacle_odds:.2f}")
            self.logger.info("")
            self.logger.info("ARBITRAGE SUMMARY:")
            self.logger.info(f"  - Total Stake: ${opportunity.stake_bet365 + opportunity.stake_pinnacle:.2f}")
            self.logger.info(f"  - Arbitrage %: {opportunity.arb_percentage:.2f}%")
            self.logger.info(f"  - Expected Profit: ${expected_profit:.2f}")
            self.logger.info(f"  - ROI: {(expected_profit / (opportunity.stake_bet365 + opportunity.stake_pinnacle) * 100):.2f}%")
            self.logger.info("=" * 80)
            
            arbitrage_record = {
                'timestamp': datetime.now().isoformat(),
                'event': opportunity.event_name,
                'bet365_odds': opportunity.bet365_odds,
                'pinnacle_odds': opportunity.pinnacle_odds,
                'stake_bet365': opportunity.stake_bet365,
                'stake_pinnacle': opportunity.stake_pinnacle,
                'expected_profit': expected_profit,
                'arb_percentage': opportunity.arb_percentage,
                'demo': True
            }
            
            self.placed_bets.append(arbitrage_record)
            
        except Exception as e:
            self.logger.error(f"DEMO ERROR: Failed to process arbitrage: {e}", exc_info=True)
    
    def _handle_failed_second_bet(self, first_bet_id: str, opportunity: ArbitrageOpportunity):
        """
        Handle case where second bet fails after first bet is placed
        Job requirement: "Tratamento de erros como... impossibilidade de fazer a segunda aposta"
        
        Options:
        1. Accept the loss and continue (single bet risk)
        2. Try to hedge on another bookmaker
        3. Log for manual intervention
        """
        self.logger.critical(
            f"PARTIAL ARBITRAGE: First bet placed ({first_bet_id}) but second bet failed. "
            f"Event: {opportunity.event_name}, Exposed stake: ${opportunity.stake_bet365:.2f}"
        )
        
        # Create partial arbitrage record
        bet365_bet = BetRecord(
            timestamp=datetime.now().isoformat(),
            event_name=opportunity.event_name,
            sport=opportunity.sport,
            market_type=opportunity.market_type,
            bookmaker='Bet365',
            bet_id=first_bet_id,
            stake=opportunity.stake_bet365,
            odds=opportunity.bet365_odds,
            expected_return=opportunity.stake_bet365 * opportunity.bet365_odds,
            status='pending'
        )
        
        arb_record = ArbitrageRecord(
            timestamp=datetime.now().isoformat(),
            event_name=opportunity.event_name,
            sport=opportunity.sport,
            arb_percentage=opportunity.arb_percentage,
            total_stake=opportunity.stake_bet365,  # Only first bet placed
            expected_profit=-opportunity.stake_bet365,  # Potential loss
            bet365_bet=bet365_bet,
            pinnacle_bet=None,
            status='partial',
            error_message='Second bet (Pinnacle) failed to place'
        )
        
        # Track the partial arbitrage
        self.bet_tracker.add_arbitrage(arb_record)
        
        # Send webhook notification
        if self.webhook:
            self.webhook.send_arbitrage_notification(arb_record)
            self.webhook.send_error_notification(
                'partial_arbitrage',
                'Second bet failed after first bet placed',
                {
                    'event': opportunity.event_name,
                    'first_bet_id': first_bet_id,
                    'exposed_stake': opportunity.stake_bet365
                }
            )
        
        # TODO: Implement hedging strategy or cancellation if supported by bookmaker
    
    def _execute_arbitrage(self, opportunity: ArbitrageOpportunity):
        """Execute real arbitrage opportunity"""
        try:
            self.logger.info("=" * 80)
            self.logger.info("REAL MODE - EXECUTING ARBITRAGE")
            self.logger.info("=" * 80)
            self.logger.info(f"Event: {opportunity.event_name}")
            self.logger.info(f"Expected Profit: ${opportunity.expected_profit:.2f}")
            
            bet365_id = None
            pinnacle_id = None
            bet365_bet = None
            pinnacle_bet = None
            
            # Place Bet365 bet
            if self.bet365 and opportunity.bet365_url:
                self.logger.info("")
                self.logger.info("STEP 1/2: Placing Bet365 Bet")
                self.logger.info(f"  - Stake: ${opportunity.stake_bet365:.2f}")
                self.logger.info(f"  - Odds: {opportunity.bet365_odds}")
                try:
                    bet365_id = self.bet365.place_bet(
                        event_url=opportunity.bet365_url,
                        stake=opportunity.stake_bet365,
                        expected_odds=opportunity.bet365_odds,
                        market_type=opportunity.market_type,
                        selection=getattr(opportunity, 'bet365_selection', None)
                    )
                    if not bet365_id:
                        self.logger.error("  - Bet365 bet placement: FAILED")
                        return
                    
                    self.logger.info(f"  - Bet365 bet placement: SUCCESS")
                    self.logger.info(f"  - Bet ID: {bet365_id}")
                    
                    # Create bet record
                    bet365_bet = BetRecord(
                        timestamp=datetime.now().isoformat(),
                        event_name=opportunity.event_name,
                        sport=opportunity.sport,
                        market_type=opportunity.market_type,
                        bookmaker='Bet365',
                        bet_id=bet365_id,
                        stake=opportunity.stake_bet365,
                        odds=opportunity.bet365_odds,
                        expected_return=opportunity.stake_bet365 * opportunity.bet365_odds,
                        status='pending'
                    )
                    
                    # Send webhook notification
                    if self.webhook:
                        self.webhook.send_bet_notification(bet365_bet)
                    
                except Exception as e:
                    severity = self.error_handler.handle_error(e, "Bet365 bet placement")
                    if severity == ErrorSeverity.CRITICAL:
                        raise
                    return
            
            # Place Pinnacle bet
            if self.pinnacle and opportunity.pinnacle_url:
                self.logger.info("")
                self.logger.info("STEP 2/2: Placing Pinnacle Bet")
                self.logger.info(f"  - Stake: ${opportunity.stake_pinnacle:.2f}")
                self.logger.info(f"  - Odds: {opportunity.pinnacle_odds}")
                try:
                    pinnacle_id = self.pinnacle.place_bet(
                        event_url=opportunity.pinnacle_url,
                        stake=opportunity.stake_pinnacle,
                        expected_odds=opportunity.pinnacle_odds,
                        market_type=opportunity.market_type,
                        selection=getattr(opportunity, 'pinnacle_selection', None)
                    )
                    if not pinnacle_id:
                        self.logger.error("  - Pinnacle bet placement: FAILED")
                        # Handle partial arbitrage
                        self._handle_failed_second_bet(bet365_id, opportunity)
                        return
                    
                    self.logger.info(f"  - Pinnacle bet placement: SUCCESS")
                    self.logger.info(f"  - Bet ID: {pinnacle_id}")
                    
                    # Create bet record
                    pinnacle_bet = BetRecord(
                        timestamp=datetime.now().isoformat(),
                        event_name=opportunity.event_name,
                        sport=opportunity.sport,
                        market_type=opportunity.market_type,
                        bookmaker='Pinnacle',
                        bet_id=pinnacle_id,
                        stake=opportunity.stake_pinnacle,
                        odds=opportunity.pinnacle_odds,
                        expected_return=opportunity.stake_pinnacle * opportunity.pinnacle_odds,
                        status='pending'
                    )
                    
                    # Send webhook notification
                    if self.webhook:
                        self.webhook.send_bet_notification(pinnacle_bet)
                    
                except Exception as e:
                    severity = self.error_handler.handle_error(e, "Pinnacle bet placement")
                    # Handle partial arbitrage
                    self._handle_failed_second_bet(bet365_id, opportunity)
                    return
            
            # Create successful arbitrage record
            arb_record = ArbitrageRecord(
                timestamp=datetime.now().isoformat(),
                event_name=opportunity.event_name,
                sport=opportunity.sport,
                arb_percentage=opportunity.arb_percentage,
                total_stake=opportunity.stake_bet365 + opportunity.stake_pinnacle,
                expected_profit=opportunity.expected_profit,
                bet365_bet=bet365_bet,
                pinnacle_bet=pinnacle_bet,
                status='completed',
                error_message=''
            )
            
            # Track the arbitrage
            self.bet_tracker.add_arbitrage(arb_record)
            
            # Send webhook notification
            if self.webhook:
                self.webhook.send_arbitrage_notification(arb_record)
            
            # Add to placed bets (legacy)
            arbitrage_record = {
                'timestamp': datetime.now().isoformat(),
                'event': opportunity.event_name,
                'bet365_bet_id': bet365_id,
                'pinnacle_bet_id': pinnacle_id,
                'stake_bet365': opportunity.stake_bet365,
                'stake_pinnacle': opportunity.stake_pinnacle,
                'expected_profit': opportunity.expected_profit,
                'arb_percentage': opportunity.arb_percentage,
                'demo': False
            }
            self.placed_bets.append(arbitrage_record)
            
            self.logger.info("")
            self.logger.info("ARBITRAGE EXECUTION: COMPLETED SUCCESSFULLY")
            self.logger.info(f"  - Bet365 ID: {bet365_id}")
            self.logger.info(f"  - Pinnacle ID: {pinnacle_id}")
            self.logger.info(f"  - Total Stake: ${opportunity.stake_bet365 + opportunity.stake_pinnacle:.2f}")
            self.logger.info(f"  - Expected Profit: ${opportunity.expected_profit:.2f}")
            self.logger.info(f"  - ROI: {(opportunity.expected_profit / (opportunity.stake_bet365 + opportunity.stake_pinnacle) * 100):.2f}%")
            self.logger.info("=" * 80)
            
        except Exception as e:
            severity = self.error_handler.handle_error(e, "Arbitrage execution")
            if self.error_handler.should_stop_bot(e):
                self.logger.critical("Critical error - stopping bot")
                self.stop()
                raise
    
    def stop(self):
        """Stop the bot"""
        self.logger.info("\n" + "=" * 80)
        self.logger.info("STOPPING ARBITRAGE BOT")
        self.logger.info("=" * 80)
        self.is_running = False
        
        # Send final daily summary
        if self.webhook and self.last_summary_date:
            self.logger.info("Sending final daily summary...")
            today_summary = self.bet_tracker.get_daily_summary()
            self.webhook.send_daily_summary(today_summary)
            self.logger.info("  - Daily summary sent")
        
        # Print session summary
        self.logger.info("Generating session summary...")
        self.bet_tracker.print_summary()
        
        # Stop Telegram listener if using Telegram
        if isinstance(self.signal_provider, TelegramSignalProvider):
            self.signal_provider.stop_listening()
        
        # Cleanup betting clients
        if self.bet365 and not self.demo_mode:
            self.logger.info("Logging out from Bet365...")
            try:
                self.bet365.logout()
                self.logger.info("  - Bet365 logout: SUCCESS")
            except Exception as e:
                self.logger.error(f"  - Bet365 logout ERROR: {e}")
        
        if self.pinnacle:
            self.logger.info("Logging out from Pinnacle...")
            try:
                self.pinnacle.logout()
                self.logger.info("  - Pinnacle logout: SUCCESS")
            except Exception as e:
                self.logger.error(f"  - Pinnacle logout ERROR: {e}")
        
        self.logger.info("=" * 80)
        self.logger.info("ARBITRAGE BOT STOPPED SUCCESSFULLY")
        self.logger.info("=" * 80)

if __name__ == "__main__":
    bot = ArbitrageBot()
    
    try:
        bot.start()
    except KeyboardInterrupt:
        bot.stop()
    except Exception as e:
        logging.error(f"Fatal error: {e}")
        bot.stop()