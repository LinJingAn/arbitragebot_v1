"""
WebSocket Signal Provider - Receives real-time arbitrage signals via WSS
Connects to client's WebSocket endpoint for instant signal delivery
"""
import logging
import json
import asyncio
import websockets
from typing import List, Dict, Optional, Callable
from datetime import datetime
import threading


class WebSocketSignalProvider:
    """
    Receives arbitrage signals via WebSocket connection
    Real-time signal delivery with automatic reconnection
    """
    
    def __init__(self, 
                 wss_url: str, 
                 api_key: str = None,
                 reconnect_delay: int = 5,
                 max_reconnect_attempts: int = 10):
        """
        Initialize WebSocket signal provider
        
        Args:
            wss_url: WebSocket URL (e.g., wss://example.com/signals)
            api_key: Optional API key for authentication
            reconnect_delay: Delay between reconnection attempts (seconds)
            max_reconnect_attempts: Maximum reconnection attempts before giving up
        """
        self.wss_url = wss_url
        self.api_key = api_key
        self.reconnect_delay = reconnect_delay
        self.max_reconnect_attempts = max_reconnect_attempts
        
        self.logger = logging.getLogger(__name__)
        self.websocket = None
        self.is_connected = False
        self.is_running = False
        
        # Signal queue for thread-safe communication
        self.signal_queue: asyncio.Queue = None
        self.signal_callback: Optional[Callable] = None
        
        # Connection tracking
        self.reconnect_attempts = 0
        self.last_signal_time = None
        
        # Threading
        self.ws_thread = None
        self.loop = None
    
    def set_signal_callback(self, callback: Callable[[Dict], None]):
        """
        Set callback function to be called when signal is received
        
        Args:
            callback: Function to call with signal data
        """
        self.signal_callback = callback
    
    async def _connect(self):
        """Establish WebSocket connection"""
        try:
            # Add authentication headers if API key provided
            extra_headers = {}
            if self.api_key:
                extra_headers['Authorization'] = f'Bearer {self.api_key}'
            
            self.logger.info(f"Connecting to WebSocket: {self.wss_url}")
            
            self.websocket = await websockets.connect(
                self.wss_url,
                extra_headers=extra_headers,
                ping_interval=20,
                ping_timeout=10
            )
            
            self.is_connected = True
            self.reconnect_attempts = 0
            self.logger.info("WebSocket connected successfully")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect to WebSocket: {e}")
            self.is_connected = False
            return False
    
    async def _listen(self):
        """Listen for incoming WebSocket messages"""
        while self.is_running:
            try:
                if not self.is_connected:
                    # Attempt reconnection
                    if self.reconnect_attempts < self.max_reconnect_attempts:
                        self.reconnect_attempts += 1
                        self.logger.info(
                            f"Reconnection attempt {self.reconnect_attempts}/"
                            f"{self.max_reconnect_attempts}"
                        )
                        
                        if await self._connect():
                            continue
                        else:
                            await asyncio.sleep(self.reconnect_delay)
                            continue
                    else:
                        self.logger.critical(
                            f"Max reconnection attempts reached. Stopping WebSocket listener."
                        )
                        break
                
                # Receive message
                try:
                    message = await asyncio.wait_for(
                        self.websocket.recv(),
                        timeout=60.0  # 60 second timeout
                    )
                    
                    # Parse and process message
                    await self._process_message(message)
                    
                except asyncio.TimeoutError:
                    # No message received in timeout period, send ping
                    try:
                        pong = await self.websocket.ping()
                        await asyncio.wait_for(pong, timeout=10)
                        self.logger.debug("WebSocket ping successful")
                    except Exception:
                        self.logger.warning("WebSocket ping failed, reconnecting...")
                        self.is_connected = False
                        await self._close_connection()
                
                except websockets.exceptions.ConnectionClosed:
                    self.logger.warning("WebSocket connection closed, reconnecting...")
                    self.is_connected = False
                    await self._close_connection()
                
            except Exception as e:
                self.logger.error(f"Error in WebSocket listen loop: {e}")
                self.is_connected = False
                await self._close_connection()
                await asyncio.sleep(self.reconnect_delay)
    
    async def _process_message(self, message: str):
        """
        Process received WebSocket message
        
        Args:
            message: Raw message string from WebSocket
        """
        try:
            # Parse JSON message
            data = json.loads(message)
            
            self.logger.debug(f"Received WebSocket message: {data}")
            
            # Check message type
            message_type = data.get('type', data.get('event_type', 'signal'))
            
            if message_type == 'ping' or message_type == 'heartbeat':
                # Respond to ping/heartbeat
                self.logger.debug("Received heartbeat")
                return
            
            elif message_type == 'signal' or message_type == 'arbitrage':
                # Process arbitrage signal
                signal_data = data.get('data', data)
                normalized_signal = self._normalize_signal(signal_data)
                
                if normalized_signal:
                    self.last_signal_time = datetime.now()
                    
                    # Add to queue if available
                    if self.signal_queue:
                        await self.signal_queue.put(normalized_signal)
                    
                    # Call callback if set
                    if self.signal_callback:
                        # Run callback in executor to avoid blocking
                        loop = asyncio.get_event_loop()
                        await loop.run_in_executor(None, self.signal_callback, normalized_signal)
                    
                    self.logger.info(f"Processed signal: {normalized_signal.get('event_name')}")
            
            elif message_type == 'error':
                # Handle error message
                error_msg = data.get('message', 'Unknown error')
                self.logger.error(f"Received error from WebSocket: {error_msg}")
            
            else:
                self.logger.warning(f"Unknown message type: {message_type}")
                
        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse WebSocket message as JSON: {e}, Message: {message[:200]}")
        except Exception as e:
            self.logger.error(f"Error processing WebSocket message: {e}")
    
    def _normalize_signal(self, signal: Dict) -> Optional[Dict]:
        """
        Normalize signal data to expected format
        
        Args:
            signal: Raw signal data from WebSocket
            
        Returns:
            Normalized signal dictionary or None if invalid
        """
        try:
            # Extract event name
            event_name = (
                signal.get('event') or 
                signal.get('event_name') or 
                signal.get('match') or
                signal.get('fixture')
            )
            
            if not event_name:
                # Try to construct from teams
                home = signal.get('home_team', signal.get('home', ''))
                away = signal.get('away_team', signal.get('away', ''))
                if home and away:
                    event_name = f"{home} vs {away}"
                else:
                    self.logger.warning("Could not extract event name from signal")
                    return None
            
            # Extract odds
            bet365_odds = float(signal.get('bet365_odds', signal.get('bet365', {}).get('odds', 0)))
            pinnacle_odds = float(signal.get('pinnacle_odds', signal.get('pinnacle', {}).get('odds', 0)))
            
            # Validate odds
            if bet365_odds <= 1.0 or pinnacle_odds <= 1.0:
                self.logger.debug(f"Invalid odds: Bet365={bet365_odds}, Pinnacle={pinnacle_odds}")
                return None
            
            # Extract stakes (new feature from client)
            bet365_stake = signal.get('bet365_stake', signal.get('bet365', {}).get('stake'))
            pinnacle_stake = signal.get('pinnacle_stake', signal.get('pinnacle', {}).get('stake'))
            
            normalized = {
                'event_name': event_name,
                'sport': signal.get('sport', signal.get('sport_type', 'Unknown')),
                'market_type': signal.get('market_type', signal.get('market', 'Match Odds')),
                'bet365_odds': bet365_odds,
                'pinnacle_odds': pinnacle_odds,
                'bet365_selection': signal.get('bet365_selection', signal.get('bet365', {}).get('selection', '')),
                'pinnacle_selection': signal.get('pinnacle_selection', signal.get('pinnacle', {}).get('selection', '')),
                'event_time': signal.get('event_time', signal.get('time', signal.get('start_time', ''))),
                'bet365_url': signal.get('bet365_url', signal.get('bet365', {}).get('url', '')),
                'pinnacle_url': signal.get('pinnacle_url', signal.get('pinnacle', {}).get('url', '')),
                'arb_percentage': float(signal.get('arb_percentage', signal.get('profit', 0))),
                'timestamp': datetime.now().isoformat()
            }
            
            # Add stake information if provided
            if bet365_stake:
                normalized['bet365_stake'] = float(bet365_stake)
            if pinnacle_stake:
                normalized['pinnacle_stake'] = float(pinnacle_stake)
            
            # Calculate arbitrage percentage if not provided
            if normalized['arb_percentage'] == 0:
                normalized['arb_percentage'] = (1/bet365_odds + 1/pinnacle_odds) * 100
            
            return normalized
            
        except (ValueError, KeyError, TypeError) as e:
            self.logger.error(f"Error normalizing signal: {e}, Signal: {signal}")
            return None
    
    async def _close_connection(self):
        """Close WebSocket connection"""
        if self.websocket:
            try:
                await self.websocket.close()
            except Exception:
                pass
            self.websocket = None
        self.is_connected = False
    
    def start_listening(self):
        """Start listening for WebSocket signals in background thread"""
        if self.is_running:
            self.logger.warning("WebSocket listener already running")
            return
        
        self.is_running = True
        
        # Start WebSocket listener in separate thread
        self.ws_thread = threading.Thread(target=self._run_async_loop, daemon=True)
        self.ws_thread.start()
        
        self.logger.info("WebSocket signal listener started")
    
    def _run_async_loop(self):
        """Run asyncio event loop in thread"""
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        
        # Create signal queue
        self.signal_queue = asyncio.Queue()
        
        # Run listen coroutine
        self.loop.run_until_complete(self._listen())
    
    def stop_listening(self):
        """Stop listening for WebSocket signals"""
        self.logger.info("Stopping WebSocket signal listener...")
        self.is_running = False
        
        if self.loop:
            # Schedule close connection
            asyncio.run_coroutine_threadsafe(self._close_connection(), self.loop)
            
            # Stop loop
            self.loop.call_soon_threadsafe(self.loop.stop)
        
        if self.ws_thread:
            self.ws_thread.join(timeout=5)
        
        self.logger.info("WebSocket signal listener stopped")
    
    def get_arbitrage_signals(self) -> List[Dict]:
        """
        Get accumulated signals from queue (for polling compatibility)
        
        Returns:
            List of signal dictionaries
        """
        signals = []
        
        if not self.signal_queue:
            return signals
        
        # Get all available signals from queue without blocking
        try:
            while not self.signal_queue.empty():
                try:
                    signal = self.signal_queue.get_nowait()
                    signals.append(signal)
                except asyncio.QueueEmpty:
                    break
        except Exception as e:
            self.logger.error(f"Error getting signals from queue: {e}")
        
        return signals
    
    def is_healthy(self) -> bool:
        """
        Check if WebSocket connection is healthy
        
        Returns:
            True if connected and recently received signals
        """
        if not self.is_connected:
            return False
        
        # Check if we received signal recently (within last 5 minutes)
        if self.last_signal_time:
            time_since_last = (datetime.now() - self.last_signal_time).total_seconds()
            if time_since_last > 300:  # 5 minutes
                self.logger.warning(f"No signals received in {time_since_last/60:.1f} minutes")
                return False
        
        return True

