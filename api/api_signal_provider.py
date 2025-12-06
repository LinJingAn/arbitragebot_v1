"""
API Signal Provider - Polls API for JSON arbitrage signals
Matches job requirements: "Leitura e interpretação de dados json recebidos da api de sinais"

Supports multiple API providers:
- OddsJam API
- BetBurger API
- RebelBetting API
- The Odds API
- Custom JSON APIs
"""
import logging
import requests
import time
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import os

class APISignalProvider:
    """
    Polls API for arbitrage signals in JSON format
    Supports multiple popular arbitrage API providers
    """
    
    # Provider-specific configurations
    PROVIDER_CONFIGS = {
        'oddsjam': {
            'auth_header': 'Authorization',
            'auth_format': 'Bearer {key}',
            'bookmaker_field_map': {
                'bet365': ['bet365', 'Bet365'],
                'pinnacle': ['pinnacle', 'Pinnacle']
            }
        },
        'betburger': {
            'auth_header': 'X-API-Key',
            'auth_format': '{key}',
            'bookmaker_field_map': {
                'bet365': ['bet365', 'Bet 365'],
                'pinnacle': ['pinnacle', 'Pinnacle']
            }
        },
        'rebelbetting': {
            'auth_header': 'Authorization',
            'auth_format': 'Bearer {key}',
            'bookmaker_field_map': {
                'bet365': ['bet365', 'Bet365'],
                'pinnacle': ['pinnacle', 'Pinnacle']
            }
        },
        'theoddsapi': {
            'auth_header': 'x-api-key',
            'auth_format': '{key}',
            'bookmaker_field_map': {
                'bet365': ['bet365_eu', 'bet365'],
                'pinnacle': ['pinnacle']
            }
        },
        'custom': {
            'auth_header': 'Authorization',
            'auth_format': 'Bearer {key}',
            'bookmaker_field_map': {
                'bet365': ['bet365', 'Bet365'],
                'pinnacle': ['pinnacle', 'Pinnacle']
            }
        }
    }
    
    def __init__(self, api_url: str, api_key: str = None, polling_interval: int = 10, provider: str = 'custom'):
        """
        Initialize API signal provider
        
        Args:
            api_url: URL of the signal API endpoint
            api_key: API key for authentication (if required)
            polling_interval: Interval between API polls in seconds
            provider: Provider type ('oddsjam', 'betburger', 'rebelbetting', 'theoddsapi', 'custom')
        """
        self.api_url = api_url
        self.api_key = api_key
        self.polling_interval = polling_interval
        self.provider = provider.lower()
        self.logger = logging.getLogger(__name__)
        self.last_poll_time = None
        self.consecutive_failures = 0
        self.max_consecutive_failures = 5
        
        # Get provider config
        self.provider_config = self.PROVIDER_CONFIGS.get(self.provider, self.PROVIDER_CONFIGS['custom'])
        
        self.logger.info(f"Initialized API provider: {self.provider} - URL: {self.api_url}")
        
    def get_arbitrage_signals(self) -> List[Dict]:
        """
        Poll API and get arbitrage signals in JSON format
        
        Returns:
            List of signal dictionaries with required fields
        """
        try:
            headers = self._build_headers()
            
            self.logger.debug(f"Polling API: {self.api_url}")
            response = requests.get(
                self.api_url,
                headers=headers,
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                self.last_poll_time = datetime.now()
                self.consecutive_failures = 0  # Reset failure counter
                
                # Parse response - adjust based on actual API format
                signals = self._parse_api_response(data)
                
                self.logger.info(f"Retrieved {len(signals)} signals from API")
                return signals
            
            elif response.status_code == 401:
                self.logger.error(f"API authentication failed - check your API_KEY")
                self.consecutive_failures += 1
                return []
            
            elif response.status_code == 429:
                self.logger.warning(f"API rate limit exceeded - waiting before retry")
                self.consecutive_failures += 1
                time.sleep(60)  # Wait 1 minute before next attempt
                return []
            
            else:
                self.logger.error(f"API request failed: {response.status_code} - {response.text[:200]}")
                self.consecutive_failures += 1
                return []
                
        except requests.exceptions.Timeout:
            self.logger.error(f"API request timeout after 30 seconds")
            self.consecutive_failures += 1
            return []
        
        except requests.exceptions.ConnectionError as e:
            self.logger.error(f"Connection error to API: {e}")
            self.consecutive_failures += 1
            return []
        
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error polling API: {e}")
            self.consecutive_failures += 1
            return []
        
        except Exception as e:
            self.logger.error(f"Unexpected error getting signals: {e}")
            self.consecutive_failures += 1
            return []
        
        finally:
            # Check if we've had too many consecutive failures
            if self.consecutive_failures >= self.max_consecutive_failures:
                self.logger.critical(f"API has failed {self.consecutive_failures} times consecutively - check API configuration")
    
    def _build_headers(self) -> Dict[str, str]:
        """Build request headers based on provider configuration"""
        headers = {
            'Content-Type': 'application/json',
            'User-Agent': 'ArbitrageBot/1.0'
        }
        
        if self.api_key:
            auth_header = self.provider_config['auth_header']
            auth_format = self.provider_config['auth_format']
            headers[auth_header] = auth_format.format(key=self.api_key)
        
        return headers
    
    def _parse_api_response(self, data: Dict) -> List[Dict]:
        """
        Parse API response to extract arbitrage signals
        
        Supports multiple response formats:
        1. Direct array: [{"event": "...", "bet365_odds": 2.1, ...}, ...]
        2. Nested: {"signals": [{"event": "...", ...}, ...]}
        3. OddsJam format: {"data": {"arbitrages": [...]}}
        4. BetBurger format: {"result": [{"event": {...}, "bookmakers": [...]}]}
        5. The Odds API format: [{"sport": "...", "home_team": "...", "bookmakers": [...]}]
        """
        signals = []
        
        try:
            # Handle different response structures
            if isinstance(data, list):
                # Direct array of signals (The Odds API format or simple array)
                raw_signals = data
            elif isinstance(data, dict):
                # Check for nested structures (provider-specific)
                if 'arbitrages' in data:
                    raw_signals = data['arbitrages']
                elif 'data' in data:
                    if isinstance(data['data'], dict) and 'arbitrages' in data['data']:
                        # OddsJam nested format
                        raw_signals = data['data']['arbitrages']
                    else:
                        raw_signals = data['data']
                elif 'result' in data:
                    # BetBurger format
                    raw_signals = data['result']
                elif 'signals' in data:
                    raw_signals = data['signals']
                elif 'results' in data:
                    raw_signals = data['results']
                elif 'arbs' in data:
                    raw_signals = data['arbs']
                else:
                    # Single signal object
                    raw_signals = [data]
            else:
                self.logger.warning(f"Unexpected API response format: {type(data)}")
                return []
            
            # Ensure raw_signals is a list
            if not isinstance(raw_signals, list):
                raw_signals = [raw_signals]
            
            # Normalize each signal
            for raw_signal in raw_signals:
                normalized = self._normalize_signal(raw_signal)
                if normalized:
                    signals.append(normalized)
            
            self.logger.debug(f"Parsed {len(signals)} valid signals from {len(raw_signals)} raw signals")
            return signals
            
        except Exception as e:
            self.logger.error(f"Error parsing API response: {e}")
            return []
    
    def _normalize_signal(self, signal: Dict) -> Optional[Dict]:
        """
        Normalize signal data to expected format
        
        Handles multiple provider formats:
        - OddsJam: {"event": {...}, "bookmaker_1": {...}, "bookmaker_2": {...}}
        - BetBurger: {"event": {...}, "bookmakers": [{...}, {...}]}
        - The Odds API: {"sport": "...", "home_team": "...", "bookmakers": [{...}, {...}]}
        - Custom: Direct fields like bet365_odds, pinnacle_odds
        """
        try:
            # Extract event name
            event_name = self._extract_event_name(signal)
            if not event_name or event_name == 'Unknown Event':
                self.logger.debug(f"Could not extract event name from signal")
                return None
            
            # Extract bookmaker odds
            bet365_odds, bet365_url, bet365_selection = self._extract_bookmaker_data(signal, 'bet365')
            pinnacle_odds, pinnacle_url, pinnacle_selection = self._extract_bookmaker_data(signal, 'pinnacle')
            
            # Validate odds
            if not bet365_odds or not pinnacle_odds:
                self.logger.debug(f"Missing odds: Bet365={bet365_odds}, Pinnacle={pinnacle_odds}")
                return None
            
            if bet365_odds <= 1.0 or pinnacle_odds <= 1.0:
                self.logger.debug(f"Invalid odds in signal: Bet365={bet365_odds}, Pinnacle={pinnacle_odds}")
                return None
            
            # Extract sport and market
            sport = self._extract_sport(signal)
            market_type = self._extract_market_type(signal)
            
            normalized = {
                'event_name': event_name,
                'sport': sport,
                'market_type': market_type,
                'bet365_odds': bet365_odds,
                'pinnacle_odds': pinnacle_odds,
                'bet365_selection': bet365_selection,
                'pinnacle_selection': pinnacle_selection,
                'event_time': signal.get('event_time') or signal.get('time') or signal.get('start_time') or signal.get('commence_time', ''),
                'bet365_url': bet365_url,
                'pinnacle_url': pinnacle_url,
                'arb_percentage': float(signal.get('arb_percentage', 0)) or float(signal.get('profit_percent', 0)) or 0,
                'timestamp': datetime.now().isoformat()
            }
            
            # Calculate arbitrage percentage if not provided
            if normalized['arb_percentage'] == 0:
                normalized['arb_percentage'] = (1/bet365_odds + 1/pinnacle_odds) * 100
            
            return normalized
            
        except (ValueError, KeyError, TypeError) as e:
            self.logger.error(f"Error normalizing signal: {e}, Signal: {signal}")
            return None
    
    def _extract_event_name(self, signal: Dict) -> str:
        """Extract event name from various signal formats"""
        # Direct event field
        if 'event' in signal:
            if isinstance(signal['event'], str):
                return signal['event']
            elif isinstance(signal['event'], dict):
                # Event object with name field
                return signal['event'].get('name', signal['event'].get('title', ''))
        
        # Other common fields
        event_name = (
            signal.get('event_name') or 
            signal.get('match') or
            signal.get('game') or
            signal.get('fixture')
        )
        
        if event_name:
            return event_name
        
        # Construct from home/away teams
        home = signal.get('home_team', signal.get('home', ''))
        away = signal.get('away_team', signal.get('away', ''))
        if home and away:
            return f"{home} vs {away}"
        
        return 'Unknown Event'
    
    def _extract_sport(self, signal: Dict) -> str:
        """Extract sport from signal"""
        return (
            signal.get('sport') or 
            signal.get('sport_type') or 
            signal.get('sport_key') or
            signal.get('league', {}).get('sport') if isinstance(signal.get('league'), dict) else signal.get('league') or
            'Unknown'
        )
    
    def _extract_market_type(self, signal: Dict) -> str:
        """Extract market type from signal"""
        return (
            signal.get('market_type') or 
            signal.get('market') or 
            signal.get('bet_type') or
            signal.get('market_name') or
            'Match Odds'
        )
    
    def _extract_bookmaker_data(self, signal: Dict, bookmaker: str) -> Tuple[Optional[float], str, str]:
        """
        Extract odds, URL, and selection for a specific bookmaker
        
        Returns:
            Tuple of (odds, url, selection)
        """
        odds = None
        url = ''
        selection = ''
        
        # Direct fields (custom format)
        direct_odds_field = f'{bookmaker}_odds'
        direct_url_field = f'{bookmaker}_url'
        direct_selection_field = f'{bookmaker}_selection'
        
        if direct_odds_field in signal:
            odds = float(signal[direct_odds_field])
            url = signal.get(direct_url_field, '')
            selection = signal.get(direct_selection_field, '')
            return odds, url, selection
        
        # Bookmakers array format (BetBurger, The Odds API)
        if 'bookmakers' in signal and isinstance(signal['bookmakers'], list):
            bookmaker_matches = self.provider_config['bookmaker_field_map'][bookmaker]
            for bm_data in signal['bookmakers']:
                bm_name = bm_data.get('name', bm_data.get('key', '')).lower()
                if any(match.lower() in bm_name for match in bookmaker_matches):
                    # Extract odds from bookmaker data
                    odds = self._extract_odds_from_bookmaker(bm_data)
                    url = bm_data.get('url', bm_data.get('link', ''))
                    selection = bm_data.get('selection', bm_data.get('outcome', ''))
                    break
        
        # OddsJam format (bookmaker_1, bookmaker_2)
        for key in ['bookmaker_1', 'bookmaker_2', 'sportsbook_1', 'sportsbook_2']:
            if key in signal:
                bm_data = signal[key]
                bm_name = bm_data.get('name', '').lower()
                bookmaker_matches = self.provider_config['bookmaker_field_map'][bookmaker]
                if any(match.lower() in bm_name for match in bookmaker_matches):
                    odds = float(bm_data.get('odds', bm_data.get('price', 0)))
                    url = bm_data.get('url', bm_data.get('link', ''))
                    selection = bm_data.get('selection', bm_data.get('outcome', ''))
                    break
        
        return odds, url, selection
    
    def _extract_odds_from_bookmaker(self, bookmaker_data: Dict) -> Optional[float]:
        """Extract odds value from bookmaker data structure"""
        # Direct odds field
        if 'odds' in bookmaker_data:
            return float(bookmaker_data['odds'])
        if 'price' in bookmaker_data:
            return float(bookmaker_data['price'])
        
        # Markets array (The Odds API format)
        if 'markets' in bookmaker_data and isinstance(bookmaker_data['markets'], list):
            for market in bookmaker_data['markets']:
                if 'outcomes' in market and isinstance(market['outcomes'], list):
                    # Return first outcome odds (assumes signal already filtered correct outcome)
                    if market['outcomes']:
                        return float(market['outcomes'][0].get('price', market['outcomes'][0].get('odds', 0)))
        
        return None

