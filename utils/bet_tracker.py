"""
Bet Tracker - Tracks all bets and calculates profit/loss
"""
import logging
import json
import os
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from utils.webhook_notifier import BetRecord, ArbitrageRecord, DailySummary


class BetTracker:
    """
    Tracks arbitrage bets and calculates profit/loss statistics
    """
    
    def __init__(self, storage_file: str = "data/bet_history.json"):
        """
        Initialize bet tracker
        
        Args:
            storage_file: Path to JSON file for storing bet history
        """
        self.storage_file = storage_file
        self.logger = logging.getLogger(__name__)
        self.arbitrages: List[ArbitrageRecord] = []
        self.current_session_start = datetime.now()
        
        # Ensure storage directory exists
        os.makedirs(os.path.dirname(storage_file), exist_ok=True)
        
        # Load existing history
        self._load_history()
    
    def _load_history(self):
        """Load bet history from file"""
        try:
            if os.path.exists(self.storage_file):
                with open(self.storage_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # Convert dict records back to ArbitrageRecord objects
                    for record_dict in data.get('arbitrages', []):
                        # Reconstruct bet records
                        bet365_bet = None
                        if record_dict.get('bet365_bet'):
                            bet365_bet = BetRecord(**record_dict['bet365_bet'])
                        
                        pinnacle_bet = None
                        if record_dict.get('pinnacle_bet'):
                            pinnacle_bet = BetRecord(**record_dict['pinnacle_bet'])
                        
                        arb = ArbitrageRecord(
                            timestamp=record_dict['timestamp'],
                            event_name=record_dict['event_name'],
                            sport=record_dict['sport'],
                            arb_percentage=record_dict['arb_percentage'],
                            total_stake=record_dict['total_stake'],
                            expected_profit=record_dict['expected_profit'],
                            bet365_bet=bet365_bet,
                            pinnacle_bet=pinnacle_bet,
                            status=record_dict.get('status', 'pending'),
                            error_message=record_dict.get('error_message', '')
                        )
                        self.arbitrages.append(arb)
                
                self.logger.info(f"Loaded {len(self.arbitrages)} arbitrage records from history")
        except Exception as e:
            self.logger.error(f"Error loading bet history: {e}")
            self.arbitrages = []
    
    def _save_history(self):
        """Save bet history to file"""
        try:
            data = {
                'last_updated': datetime.now().isoformat(),
                'total_arbitrages': len(self.arbitrages),
                'arbitrages': [asdict(arb) for arb in self.arbitrages]
            }
            
            with open(self.storage_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            self.logger.debug(f"Saved {len(self.arbitrages)} arbitrage records to history")
        except Exception as e:
            self.logger.error(f"Error saving bet history: {e}")
    
    def add_arbitrage(self, arb_record: ArbitrageRecord):
        """
        Add an arbitrage record
        
        Args:
            arb_record: Arbitrage record to add
        """
        self.arbitrages.append(arb_record)
        self._save_history()
        self.logger.info(f"Added arbitrage record: {arb_record.event_name}")
    
    def update_arbitrage_status(self, event_name: str, timestamp: str, status: str, error_message: str = ""):
        """
        Update status of an arbitrage
        
        Args:
            event_name: Name of the event
            timestamp: Timestamp of the arbitrage
            status: New status
            error_message: Optional error message
        """
        for arb in self.arbitrages:
            if arb.event_name == event_name and arb.timestamp == timestamp:
                arb.status = status
                if error_message:
                    arb.error_message = error_message
                self._save_history()
                self.logger.info(f"Updated arbitrage status: {event_name} -> {status}")
                return
        
        self.logger.warning(f"Arbitrage not found for update: {event_name}")
    
    def get_daily_summary(self, date: Optional[datetime] = None) -> DailySummary:
        """
        Generate daily summary for a specific date
        
        Args:
            date: Date to generate summary for (default: today)
            
        Returns:
            DailySummary object
        """
        if date is None:
            date = datetime.now()
        
        date_str = date.strftime('%Y-%m-%d')
        
        # Filter arbitrages for the specific date
        daily_arbs = [
            arb for arb in self.arbitrages
            if arb.timestamp.startswith(date_str)
        ]
        
        total_arbitrages = len(daily_arbs)
        successful = len([arb for arb in daily_arbs if arb.status == 'completed'])
        failed = len([arb for arb in daily_arbs if arb.status == 'failed'])
        partial = len([arb for arb in daily_arbs if arb.status == 'partial'])
        
        total_staked = sum(arb.total_stake for arb in daily_arbs)
        
        # Calculate actual profit (only for completed arbs)
        completed_arbs = [arb for arb in daily_arbs if arb.status == 'completed']
        total_profit = sum(arb.expected_profit for arb in completed_arbs)
        
        # Win rate
        win_rate = (successful / total_arbitrages * 100) if total_arbitrages > 0 else 0
        
        # Average arb percentage
        avg_arb_percentage = (
            sum(arb.arb_percentage for arb in daily_arbs) / total_arbitrages
            if total_arbitrages > 0 else 0
        )
        
        # Bookmaker breakdown
        bookmaker_breakdown = {
            'bet365': {
                'total_bets': len([arb for arb in daily_arbs if arb.bet365_bet]),
                'total_staked': sum(arb.bet365_bet.stake for arb in daily_arbs if arb.bet365_bet),
                'success_rate': 0
            },
            'pinnacle': {
                'total_bets': len([arb for arb in daily_arbs if arb.pinnacle_bet]),
                'total_staked': sum(arb.pinnacle_bet.stake for arb in daily_arbs if arb.pinnacle_bet),
                'success_rate': 0
            }
        }
        
        # Calculate success rates
        if bookmaker_breakdown['bet365']['total_bets'] > 0:
            bet365_success = len([arb for arb in daily_arbs if arb.bet365_bet and arb.status in ['completed', 'partial']])
            bookmaker_breakdown['bet365']['success_rate'] = bet365_success / bookmaker_breakdown['bet365']['total_bets'] * 100
        
        if bookmaker_breakdown['pinnacle']['total_bets'] > 0:
            pinnacle_success = len([arb for arb in daily_arbs if arb.pinnacle_bet and arb.status in ['completed', 'partial']])
            bookmaker_breakdown['pinnacle']['success_rate'] = pinnacle_success / bookmaker_breakdown['pinnacle']['total_bets'] * 100
        
        # Collect errors
        errors = [arb.error_message for arb in daily_arbs if arb.error_message]
        
        summary = DailySummary(
            date=date_str,
            total_arbitrages=total_arbitrages,
            successful_arbitrages=successful,
            failed_arbitrages=failed,
            partial_arbitrages=partial,
            total_staked=total_staked,
            total_profit=total_profit,
            win_rate=win_rate,
            avg_arb_percentage=avg_arb_percentage,
            bookmaker_breakdown=bookmaker_breakdown,
            errors=errors[:10]  # Limit to 10 most recent errors
        )
        
        return summary
    
    def get_session_summary(self) -> Dict:
        """
        Get summary for current session
        
        Returns:
            Dictionary with session statistics
        """
        session_arbs = [
            arb for arb in self.arbitrages
            if datetime.fromisoformat(arb.timestamp) >= self.current_session_start
        ]
        
        return {
            'session_start': self.current_session_start.isoformat(),
            'session_duration_minutes': (datetime.now() - self.current_session_start).total_seconds() / 60,
            'total_arbitrages': len(session_arbs),
            'successful': len([arb for arb in session_arbs if arb.status == 'completed']),
            'failed': len([arb for arb in session_arbs if arb.status == 'failed']),
            'partial': len([arb for arb in session_arbs if arb.status == 'partial']),
            'total_staked': sum(arb.total_stake for arb in session_arbs),
            'expected_profit': sum(arb.expected_profit for arb in session_arbs if arb.status == 'completed')
        }
    
    def get_all_time_stats(self) -> Dict:
        """
        Get all-time statistics
        
        Returns:
            Dictionary with all-time statistics
        """
        if not self.arbitrages:
            return {
                'total_arbitrages': 0,
                'total_staked': 0,
                'total_profit': 0,
                'win_rate': 0,
                'avg_arb_percentage': 0,
                'best_arb_percentage': 0,
                'total_days': 0
            }
        
        completed_arbs = [arb for arb in self.arbitrages if arb.status == 'completed']
        
        total_arbitrages = len(self.arbitrages)
        total_staked = sum(arb.total_stake for arb in self.arbitrages)
        total_profit = sum(arb.expected_profit for arb in completed_arbs)
        win_rate = len(completed_arbs) / total_arbitrages * 100 if total_arbitrages > 0 else 0
        avg_arb_percentage = sum(arb.arb_percentage for arb in self.arbitrages) / total_arbitrages if total_arbitrages > 0 else 0
        best_arb_percentage = max(arb.arb_percentage for arb in self.arbitrages) if self.arbitrages else 0
        
        # Calculate total days
        if self.arbitrages:
            first_date = datetime.fromisoformat(self.arbitrages[0].timestamp)
            last_date = datetime.fromisoformat(self.arbitrages[-1].timestamp)
            total_days = (last_date - first_date).days + 1
        else:
            total_days = 0
        
        return {
            'total_arbitrages': total_arbitrages,
            'successful': len(completed_arbs),
            'failed': len([arb for arb in self.arbitrages if arb.status == 'failed']),
            'partial': len([arb for arb in self.arbitrages if arb.status == 'partial']),
            'total_staked': total_staked,
            'total_profit': total_profit,
            'win_rate': win_rate,
            'avg_arb_percentage': avg_arb_percentage,
            'best_arb_percentage': best_arb_percentage,
            'total_days': total_days,
            'roi': (total_profit / total_staked * 100) if total_staked > 0 else 0
        }
    
    def print_summary(self):
        """Print a formatted summary to console"""
        session = self.get_session_summary()
        all_time = self.get_all_time_stats()
        
        print("\n" + "="*60)
        print("ARBITRAGE BOT - SUMMARY")
        print("="*60)
        
        print("\nCURRENT SESSION:")
        print(f"  Duration: {session['session_duration_minutes']:.1f} minutes")
        print(f"  Total Arbitrages: {session['total_arbitrages']}")
        print(f"  Successful: {session['successful']}")
        print(f"  Failed: {session['failed']}")
        print(f"  Partial: {session['partial']}")
        print(f"  Total Staked: ${session['total_staked']:.2f}")
        print(f"  Expected Profit: ${session['expected_profit']:.2f}")
        
        print("\nALL-TIME STATISTICS:")
        print(f"  Total Days: {all_time['total_days']}")
        print(f"  Total Arbitrages: {all_time['total_arbitrages']}")
        print(f"  Win Rate: {all_time['win_rate']:.1f}%")
        print(f"  Total Staked: ${all_time['total_staked']:.2f}")
        print(f"  Total Profit: ${all_time['total_profit']:.2f}")
        print(f"  ROI: {all_time['roi']:.2f}%")
        print(f"  Avg Arb %: {all_time['avg_arb_percentage']:.2f}%")
        print(f"  Best Arb %: {all_time['best_arb_percentage']:.2f}%")
        
        print("="*60 + "\n")

