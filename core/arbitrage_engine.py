import logging
from typing import Dict, List, Optional, Tuple
from decimal import Decimal, ROUND_DOWN
from dataclasses import dataclass

@dataclass
class ArbitrageOpportunity:
    event_name: str
    market_type: str
    bet365_odds: float
    pinnacle_odds: float
    bet365_url: str
    pinnacle_url: str
    event_time: str
    sport: str
    arb_percentage: float = 0.0
    stake_bet365: float = 0.0
    stake_pinnacle: float = 0.0
    expected_profit: float = 0.0

class ArbitrageEngine:
    def __init__(self, min_arb_percent: float = 1.02, max_stake: float = 100.0):
        self.min_arb_percent = min_arb_percent
        self.max_stake = max_stake
        self.logger = logging.getLogger(__name__)
    
    def calculate_arb_percentage(self, odds1: float, odds2: float) -> float:
        """Calculate arbitrage percentage"""
        try:
            arb_pct = (1 / odds1 + 1 / odds2) * 100
            self.logger.debug(f"Calculated arbitrage: {arb_pct:.2f}% (Odds: {odds1} vs {odds2})")
            return arb_pct
        except ZeroDivisionError:
            self.logger.error("Zero division error in arbitrage calculation")
            return float('inf')
    
    def calculate_stakes(self, odds1: float, odds2: float, total_stake: float) -> Tuple[float, float]:
        """Calculate optimal stakes for both sides of the arbitrage"""
        try:
            stake1 = (total_stake * odds2) / (odds1 + odds2)
            stake2 = (total_stake * odds1) / (odds1 + odds2)
            
            # Round down to avoid issues with bookmaker limits
            stake1 = float(Decimal(stake1).quantize(Decimal('0.01'), rounding=ROUND_DOWN))
            stake2 = float(Decimal(stake2).quantize(Decimal('0.01'), rounding=ROUND_DOWN))
            
            self.logger.debug(f"Calculated stakes: ${stake1:.2f} @ {odds1}, ${stake2:.2f} @ {odds2}")
            
            return stake1, stake2
        except ZeroDivisionError:
            self.logger.error("Zero division error in stake calculation")
            return 0, 0
    
    def find_arbitrage_opportunities(self, odds_data: List[Dict]) -> List[ArbitrageOpportunity]:
        """Find arbitrage opportunities from odds data"""
        opportunities = []
        
        self.logger.debug(f"Analyzing {len(odds_data)} event(s) for arbitrage opportunities")
        
        for event in odds_data:
            try:
                bet365_odds = event.get('bet365_odds')
                pinnacle_odds = event.get('pinnacle_odds')
                event_name = event.get('event_name', 'Unknown')
                
                if not bet365_odds or not pinnacle_odds:
                    self.logger.debug(f"  - {event_name}: Missing odds data (Bet365: {bet365_odds}, Pinnacle: {pinnacle_odds})")
                    continue
                
                # Calculate arbitrage percentage
                arb_percent = self.calculate_arb_percentage(bet365_odds, pinnacle_odds)
                
                if arb_percent < self.min_arb_percent * 100:
                    self.logger.debug(f"  - {event_name}: Arb% too low ({arb_percent:.2f}% < {self.min_arb_percent * 100:.2f}%)")
                    continue
                
                # Calculate stakes and profit
                stake_bet365, stake_pinnacle = self.calculate_stakes(
                    bet365_odds, pinnacle_odds, self.max_stake
                )
                
                expected_profit = (self.max_stake / arb_percent * 100) - self.max_stake
                
                opportunity = ArbitrageOpportunity(
                    event_name=event_name,
                    market_type=event.get('market_type', 'Match Odds'),
                    bet365_odds=bet365_odds,
                    pinnacle_odds=pinnacle_odds,
                    bet365_url=event.get('bet365_url', ''),
                    pinnacle_url=event.get('pinnacle_url', ''),
                    event_time=event.get('event_time', ''),
                    sport=event.get('sport', 'Unknown'),
                    arb_percentage=arb_percent,
                    stake_bet365=stake_bet365,
                    stake_pinnacle=stake_pinnacle,
                    expected_profit=expected_profit
                )
                
                opportunities.append(opportunity)
                self.logger.info(f"  - ARBITRAGE FOUND: {event_name}")
                self.logger.info(f"    * Arb%: {arb_percent:.2f}%")
                self.logger.info(f"    * Expected Profit: ${expected_profit:.2f}")
                self.logger.info(f"    * Bet365: ${stake_bet365:.2f} @ {bet365_odds}")
                self.logger.info(f"    * Pinnacle: ${stake_pinnacle:.2f} @ {pinnacle_odds}")
                
            except Exception as e:
                self.logger.error(f"  - Error processing event {event.get('event_name')}: {str(e)}")
                continue
        
        if opportunities:
            self.logger.info(f"Found {len(opportunities)} arbitrage opportunity(ies)")
        else:
            self.logger.debug("No arbitrage opportunities found")
        
        return sorted(opportunities, key=lambda x: x.arb_percentage, reverse=True)
    
    def validate_opportunity(self, opportunity: ArbitrageOpportunity) -> bool:
        """Validate if arbitrage opportunity is still valid"""
        self.logger.debug(f"Validating opportunity: {opportunity.event_name}")
        
        # Check if arb percentage meets minimum threshold
        if opportunity.arb_percentage < self.min_arb_percent * 100:
            self.logger.debug(f"  - Validation FAILED: Arb% {opportunity.arb_percentage:.2f}% < {self.min_arb_percent * 100:.2f}%")
            return False
        
        # Check if stakes are within limits
        if opportunity.stake_bet365 < 1 or opportunity.stake_pinnacle < 1:
            self.logger.debug(f"  - Validation FAILED: Stakes below minimum (${opportunity.stake_bet365:.2f}, ${opportunity.stake_pinnacle:.2f})")
            return False
        
        # Check if expected profit is positive
        if opportunity.expected_profit <= 0:
            self.logger.debug(f"  - Validation FAILED: Expected profit ${opportunity.expected_profit:.2f} <= 0")
            return False
        
        self.logger.debug(f"  - Validation PASSED")
        return True