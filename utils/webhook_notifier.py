"""
Webhook Notifier - Sends notifications to webhook endpoints
Job requirement: "Envio de dados via webhook para um site externo"
"""
import logging
import requests
import json
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict


@dataclass
class BetRecord:
    """Record of a placed bet"""
    timestamp: str
    event_name: str
    sport: str
    market_type: str
    bookmaker: str
    bet_id: str
    stake: float
    odds: float
    expected_return: float
    status: str = "pending"  # pending, won, lost, void


@dataclass
class ArbitrageRecord:
    """Record of an arbitrage opportunity"""
    timestamp: str
    event_name: str
    sport: str
    arb_percentage: float
    total_stake: float
    expected_profit: float
    bet365_bet: Optional[BetRecord] = None
    pinnacle_bet: Optional[BetRecord] = None
    status: str = "pending"  # pending, completed, failed, partial
    error_message: str = ""


@dataclass
class DailySummary:
    """Daily summary statistics"""
    date: str
    total_arbitrages: int
    successful_arbitrages: int
    failed_arbitrages: int
    partial_arbitrages: int
    total_staked: float
    total_profit: float
    win_rate: float
    avg_arb_percentage: float
    bookmaker_breakdown: Dict[str, Dict]
    errors: List[str]


class WebhookNotifier:
    """
    Sends webhook notifications for bet placement and daily summaries
    """
    
    def __init__(self, webhook_url: str, api_key: str = None):
        """
        Initialize webhook notifier
        
        Args:
            webhook_url: URL to send webhooks to
            api_key: Optional API key for authentication
        """
        self.webhook_url = webhook_url
        self.api_key = api_key
        self.logger = logging.getLogger(__name__)
        self.session = requests.Session()
        
        # Setup headers
        self.headers = {
            'Content-Type': 'application/json',
            'User-Agent': 'ArbitrageBot/1.0'
        }
        
        if self.api_key:
            self.headers['Authorization'] = f'Bearer {self.api_key}'
    
    def send_bet_notification(self, bet_record: BetRecord) -> bool:
        """
        Send notification when a bet is placed
        
        Args:
            bet_record: Bet record to send
            
        Returns:
            True if successful, False otherwise
        """
        try:
            payload = {
                'event_type': 'bet_placed',
                'timestamp': datetime.now().isoformat(),
                'data': asdict(bet_record)
            }
            
            response = self.session.post(
                self.webhook_url,
                headers=self.headers,
                json=payload,
                timeout=10
            )
            
            if response.status_code in [200, 201, 202]:
                self.logger.info(f"Bet notification sent successfully: {bet_record.bet_id}")
                return True
            else:
                self.logger.error(
                    f"Failed to send bet notification. "
                    f"Status: {response.status_code}, Response: {response.text[:200]}"
                )
                return False
                
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error sending bet notification: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Unexpected error sending bet notification: {e}")
            return False
    
    def send_arbitrage_notification(self, arb_record: ArbitrageRecord) -> bool:
        """
        Send notification for arbitrage execution
        
        Args:
            arb_record: Arbitrage record to send
            
        Returns:
            True if successful, False otherwise
        """
        try:
            payload = {
                'event_type': 'arbitrage_executed',
                'timestamp': datetime.now().isoformat(),
                'data': asdict(arb_record)
            }
            
            response = self.session.post(
                self.webhook_url,
                headers=self.headers,
                json=payload,
                timeout=10
            )
            
            if response.status_code in [200, 201, 202]:
                self.logger.info(f"Arbitrage notification sent successfully: {arb_record.event_name}")
                return True
            else:
                self.logger.error(
                    f"Failed to send arbitrage notification. "
                    f"Status: {response.status_code}, Response: {response.text[:200]}"
                )
                return False
                
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error sending arbitrage notification: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Unexpected error sending arbitrage notification: {e}")
            return False
    
    def send_daily_summary(self, summary: DailySummary) -> bool:
        """
        Send daily summary webhook
        Job requirement: "envio de resumos diários via webhook"
        
        Args:
            summary: Daily summary data
            
        Returns:
            True if successful, False otherwise
        """
        try:
            payload = {
                'event_type': 'daily_summary',
                'timestamp': datetime.now().isoformat(),
                'data': asdict(summary)
            }
            
            response = self.session.post(
                self.webhook_url,
                headers=self.headers,
                json=payload,
                timeout=10
            )
            
            if response.status_code in [200, 201, 202]:
                self.logger.info(f"Daily summary sent successfully for {summary.date}")
                return True
            else:
                self.logger.error(
                    f"Failed to send daily summary. "
                    f"Status: {response.status_code}, Response: {response.text[:200]}"
                )
                return False
                
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error sending daily summary: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Unexpected error sending daily summary: {e}")
            return False
    
    def send_error_notification(self, error_type: str, error_message: str, context: Dict = None) -> bool:
        """
        Send error notification
        
        Args:
            error_type: Type of error
            error_message: Error message
            context: Additional context
            
        Returns:
            True if successful, False otherwise
        """
        try:
            payload = {
                'event_type': 'error',
                'timestamp': datetime.now().isoformat(),
                'data': {
                    'error_type': error_type,
                    'error_message': error_message,
                    'context': context or {}
                }
            }
            
            response = self.session.post(
                self.webhook_url,
                headers=self.headers,
                json=payload,
                timeout=10
            )
            
            if response.status_code in [200, 201, 202]:
                self.logger.info(f"Error notification sent: {error_type}")
                return True
            else:
                self.logger.warning(
                    f"Failed to send error notification. "
                    f"Status: {response.status_code}"
                )
                return False
                
        except Exception as e:
            self.logger.error(f"Error sending error notification: {e}")
            return False
    
    def send_heartbeat(self) -> bool:
        """
        Send heartbeat to indicate bot is running
        
        Returns:
            True if successful, False otherwise
        """
        try:
            payload = {
                'event_type': 'heartbeat',
                'timestamp': datetime.now().isoformat(),
                'data': {
                    'status': 'running'
                }
            }
            
            response = self.session.post(
                self.webhook_url,
                headers=self.headers,
                json=payload,
                timeout=5
            )
            
            if response.status_code in [200, 201, 202]:
                return True
            else:
                return False
                
        except Exception:
            return False
    
    def test_webhook(self) -> bool:
        """
        Test webhook connectivity
        
        Returns:
            True if webhook is reachable, False otherwise
        """
        try:
            payload = {
                'event_type': 'test',
                'timestamp': datetime.now().isoformat(),
                'data': {
                    'message': 'Webhook test from ArbitrageBot'
                }
            }
            
            response = self.session.post(
                self.webhook_url,
                headers=self.headers,
                json=payload,
                timeout=10
            )
            
            if response.status_code in [200, 201, 202]:
                self.logger.info("Webhook test successful")
                return True
            else:
                self.logger.error(f"Webhook test failed. Status: {response.status_code}")
                return False
                
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Webhook test failed: {e}")
            return False

