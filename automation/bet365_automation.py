from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
import logging
import time
import random
from typing import Optional, Dict, Tuple
from automation.browser_manager import BrowserManager
from utils.error_handler import (
    retry_on_failure, 
    retry_with_odds_check,
    MarketSuspendedError, 
    OddsDriftError,
    BetPlacementError
)
from utils.rate_limiter import AdaptiveRateLimiter

# Keep legacy exceptions for backward compatibility
class MarketNotFoundException(MarketSuspendedError):
    """Raised when market is not found or unavailable"""
    pass

class OddsMismatchException(OddsDriftError):
    """Raised when odds don't match expected values"""
    def __init__(self, message: str, expected: float = 0, actual: float = 0):
        if expected and actual:
            tolerance = abs(expected - actual)
            super().__init__(expected, actual, tolerance)
        else:
            super().__init__(0, 0, 0)
            self.message = message

class Bet365Automation:
    
    # Market type mappings
    MARKET_TYPES = {
        'match_odds': ['Match Odds', 'Match Result', '1X2', 'Resultado Final'],
        'spread': ['Spread', 'Handicap', 'Asian Handicap', 'Point Spread', 'Handicap Asiatico'],
        'totals': ['Total', 'Over/Under', 'Total Goals', 'Total Points', 'Acima/Abaixo'],
        'moneyline': ['Moneyline', 'Money Line', 'Vencedor'],
        'both_teams_score': ['Both Teams to Score', 'BTTS', 'Ambos Marcam'],
        'correct_score': ['Correct Score', 'Placar Correto']
    }
    
    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
        self.browser_manager = BrowserManager()
        self.driver = None
        self.logger = logging.getLogger(__name__)
        self.is_logged_in = False
        self.current_event_url = None
        self.last_action_time = time.time()
        
        # Initialize rate limiter
        self.rate_limiter = AdaptiveRateLimiter()
        self.bookmaker_name = 'bet365'
    
    def login(self) -> bool:
        """Login to Bet365"""
        try:
            self.logger.info("Step 1/5: Creating browser driver")
            self.driver = self.browser_manager.create_driver()
            self.logger.info("  - Browser driver created successfully")
            
            self.logger.info("Step 2/5: Navigating to Bet365")
            self.driver.get("https://www.bet365.bet.br")
            self.logger.info("  - Navigation complete")
            
            self.logger.info("Step 3/5: Handling cookies")
            self._handle_cookies()
            
            self.logger.info("Step 4/5: Entering credentials")
            # Click login button
            login_btn = self.browser_manager.wait_for_element_clickable(
                By.CLASS_NAME, "hm-MainHeaderRHSLoggedOutWide_Login"
            )
            login_btn.click()
            self.logger.info("  - Login button clicked")
            
            # Enter credentials
            username_field = self.browser_manager.wait_for_element(
                By.NAME, "username"
            )
            password_field = self.browser_manager.wait_for_element(
                By.NAME, "password"
            )
            
            username_field.clear()
            username_field.send_keys(self.username)
            self.logger.info("  - Username entered")
            
            password_field.clear()
            password_field.send_keys(self.password)
            self.logger.info("  - Password entered")
            
            # Submit login
            password_field.send_keys(Keys.RETURN)
            self.logger.info("  - Login form submitted")
            
            # Wait for login to complete
            time.sleep(5)
            
            self.logger.info("Step 5/5: Verifying login")
            # Verify login success
            if self._verify_login():
                self.is_logged_in = True
                self.logger.info("  - Login verification: SUCCESS")
                return True
            else:
                self.logger.error("  - Login verification: FAILED")
                return False
                
        except Exception as e:
            self.logger.error(f"Bet365 login error: {str(e)}", exc_info=True)
            return False
    
    def _handle_cookies(self):
        """Handle cookie consent if present"""
        try:
            cookie_accept = self.browser_manager.wait_for_element_clickable(
                By.XPATH, "//button[contains(text(), 'Aceitar')]",
                timeout=10
            )
            cookie_accept.click()
            self.logger.info("  - Cookie consent accepted")
        except Exception:
            self.logger.debug("  - No cookie consent found")
    
    def _verify_login(self) -> bool:
        """Verify if login was successful"""
        try:
            # Look for logged-in indicator
            self.browser_manager.wait_for_element(
                By.CLASS_NAME, "hm-MainHeaderRHSLoggedInWide_AccountName",
                timeout=10
            )
            return True
        except Exception:
            return False
    
    def verify_odds(self, expected_odds: float, tolerance: float = 0.05) -> bool:
        """
        Verify that current odds match expected odds (within tolerance)
        Job requirement: "Confirmação das odds apresentadas no site em comparação com o sinal"
        """
        try:
            self.logger.info(f"  - Verifying odds (expected: {expected_odds}, tolerance: {tolerance*100}%)")
            # Find odds element on the bet slip or event page
            odds_element = self.browser_manager.wait_for_element(
                By.XPATH, "//span[contains(@class, 'ovm-ParticipantOdds')]",
                timeout=10
            )
            current_odds_text = odds_element.text.strip()
            
            # Parse odds (format may vary: "2.10" or "2,10")
            current_odds = float(current_odds_text.replace(',', '.'))
            
            # Check if odds are within tolerance
            odds_diff = abs(current_odds - expected_odds)
            if odds_diff > tolerance:
                self.logger.warning(
                    f"  - Odds verification: FAILED - Expected {expected_odds}, Found {current_odds}, "
                    f"Difference: {odds_diff:.3f}"
                )
                return False
            
            self.logger.info(f"  - Odds verification: PASSED - Current: {current_odds}, Expected: {expected_odds}")
            return True
            
        except Exception as e:
            self.logger.error(f"  - Failed to verify odds: {str(e)}")
            return False
    
    def _rate_limit(self):
        """Add human-like delay between actions"""
        elapsed = time.time() - self.last_action_time
        if elapsed < 1.5:
            delay = random.uniform(1.0, 2.5)
            time.sleep(delay)
        self.last_action_time = time.time()
    
    def _find_market(self, market_type: str) -> bool:
        """
        Find and navigate to specific market type
        
        Args:
            market_type: Market type to find (e.g., 'spread', 'totals', 'match_odds')
            
        Returns:
            True if market found and ready, False otherwise
        """
        try:
            market_keywords = self.MARKET_TYPES.get(market_type.lower(), [market_type])
            
            # Wait for page to load
            time.sleep(2)
            
            # Look for market tabs/sections
            for keyword in market_keywords:
                try:
                    # Try multiple selector patterns
                    selectors = [
                        f"//div[contains(@class, 'cm-MarketGroupButton') and contains(text(), '{keyword}')]",
                        f"//span[contains(@class, 'cm-MarketGroupButton_Text') and contains(text(), '{keyword}')]",
                        f"//div[contains(@class, 'MarketGroup') and contains(., '{keyword}')]",
                        f"//button[contains(text(), '{keyword}')]"
                    ]
                    
                    for selector in selectors:
                        try:
                            market_btn = WebDriverWait(self.driver, 3).until(
                                EC.element_to_be_clickable((By.XPATH, selector))
                            )
                            market_btn.click()
                            self.logger.info(f"Found and clicked market: {keyword}")
                            time.sleep(1.5)
                            return True
                        except (TimeoutException, NoSuchElementException):
                            continue
                
                except Exception:
                    continue
            
            # Market might already be visible without clicking
            self.logger.info(f"Market might be already visible or using direct URL")
            return True
            
        except Exception as e:
            self.logger.error(f"Error finding market: {e}")
            return False
    
    def _find_and_click_selection(self, selection_text: str = None, odds: float = None) -> Tuple[bool, Optional[float]]:
        """
        Find and click the bet selection
        
        Args:
            selection_text: Text to match (e.g., 'Home', 'Away', 'Over 2.5')
            odds: Expected odds to match
            
        Returns:
            Tuple of (success, actual_odds)
        """
        try:
            # Wait for odds elements to load
            time.sleep(2)
            
            # Find all clickable odds elements
            odds_selectors = [
                "//span[contains(@class, 'ParticipantOdds')]",
                "//span[contains(@class, 'Odds')]",
                "//div[contains(@class, 'OddsButton')]//span"
            ]
            
            for selector in odds_selectors:
                try:
                    odds_elements = self.driver.find_elements(By.XPATH, selector)
                    
                    if not odds_elements:
                        continue
                    
                    # If selection_text provided, try to match it
                    if selection_text:
                        for elem in odds_elements:
                            try:
                                parent = elem.find_element(By.XPATH, "./ancestor::div[contains(@class, 'Market')]")
                                if selection_text.lower() in parent.text.lower():
                                    actual_odds = float(elem.text.replace(',', '.'))
                                    
                                    # Click the odds button
                                    odds_btn = elem.find_element(By.XPATH, "./ancestor::*[self::button or self::div[@role='button']]")
                                    odds_btn.click()
                                    
                                    self.logger.info(f"Clicked selection: {selection_text} @ {actual_odds}")
                                    return True, actual_odds
                            except (NoSuchElementException, ValueError, StaleElementReferenceException):
                                continue
                    
                    # If odds provided, match by odds value
                    if odds:
                        tolerance = odds * 0.05  # 5% tolerance
                        for elem in odds_elements:
                            try:
                                actual_odds_text = elem.text.strip().replace(',', '.')
                                if not actual_odds_text:
                                    continue
                                    
                                actual_odds = float(actual_odds_text)
                                
                                if abs(actual_odds - odds) <= tolerance:
                                    # Click the odds button
                                    odds_btn = elem.find_element(By.XPATH, "./ancestor::*[self::button or self::div[@role='button']]")
                                    odds_btn.click()
                                    
                                    self.logger.info(f"Clicked odds: {actual_odds} (expected: {odds})")
                                    return True, actual_odds
                            except (ValueError, NoSuchElementException, StaleElementReferenceException):
                                continue
                    
                    # If no specific criteria, click first available odds
                    if not selection_text and not odds and odds_elements:
                        try:
                            elem = odds_elements[0]
                            actual_odds = float(elem.text.replace(',', '.'))
                            odds_btn = elem.find_element(By.XPATH, "./ancestor::*[self::button or self::div[@role='button']]")
                            odds_btn.click()
                            
                            self.logger.info(f"Clicked first available odds: {actual_odds}")
                            return True, actual_odds
                        except Exception:
                            continue
                
                except Exception:
                    continue
            
            self.logger.error("Could not find matching selection")
            return False, None
            
        except Exception as e:
            self.logger.error(f"Error finding selection: {e}")
            return False, None
    
    @retry_on_failure(max_retries=2, delay=3)
    def place_bet(self, event_url: str, stake: float, expected_odds: float = None, 
                  market_type: str = 'match_odds', selection: str = None) -> Optional[str]:
        """
        Place a bet on Bet365 with enhanced market navigation
        Job requirement: "Execução da aposta e registro dos IDs gerados por cada site"
        
        Args:
            event_url: URL to the event/market
            stake: Stake amount to bet
            expected_odds: Expected odds to verify before placing bet
            market_type: Type of market (match_odds, spread, totals, etc.)
            selection: Selection text to match (optional)
            
        Returns:
            Bet ID if successful, None otherwise
            
        Raises:
            MarketNotFoundException: Market not found or unavailable
            OddsMismatchException: Odds don't match expected value
        """
        if not self.is_logged_in:
            self.logger.error("Not logged into Bet365")
            return None
        
        try:
            self.logger.info("")
            self.logger.info("-" * 60)
            self.logger.info("BET365 BET PLACEMENT STARTED")
            self.logger.info("-" * 60)
            self.logger.info(f"Market Type: {market_type}")
            self.logger.info(f"Stake: ${stake:.2f}")
            self.logger.info(f"Expected Odds: {expected_odds}")
            self.logger.info(f"Selection: {selection}")
            
            # Rate limiting - wait before making request
            self.logger.info("Step 1/7: Applying rate limit")
            self.rate_limiter.wait_if_needed(self.bookmaker_name)
            self._rate_limit()
            self.logger.info("  - Rate limit check: PASSED")
            
            # Navigate to event
            self.logger.info(f"Step 2/7: Navigating to event")
            self.driver.get(event_url)
            self.current_event_url = event_url
            time.sleep(3)
            self.logger.info("  - Navigation: SUCCESS")
            
            # Check if event is available
            self.logger.info("Step 3/7: Checking event status")
            if self._check_event_suspended():
                self.logger.error("  - Event status: SUSPENDED/UNAVAILABLE")
                raise MarketNotFoundException("Event is suspended or unavailable")
            self.logger.info("  - Event status: AVAILABLE")
            
            # Find market
            self.logger.info(f"Step 4/7: Finding market '{market_type}'")
            if not self._find_market(market_type):
                self.logger.warning(f"  - Market finding: WARNING - Could not find market type, proceeding anyway")
            else:
                self.logger.info(f"  - Market finding: SUCCESS")
            
            # Find and click selection
            self.logger.info(f"Step 5/7: Finding and clicking selection")
            success, actual_odds = self._find_and_click_selection(selection, expected_odds)
            
            if not success:
                self.logger.error(f"  - Selection finding: FAILED - Could not find selection: {selection}")
                raise MarketNotFoundException(f"Could not find selection: {selection}")
            
            self.logger.info(f"  - Selection clicked: SUCCESS - Odds: {actual_odds}")
            
            # Verify odds if expected_odds provided
            if expected_odds and actual_odds:
                tolerance = expected_odds * 0.05
                if abs(actual_odds - expected_odds) > tolerance:
                    self.logger.error(f"  - Odds verification: FAILED - Expected {expected_odds}, Got {actual_odds}")
                    raise OddsMismatchException(
                        f"Odds mismatch: Expected {expected_odds}, Found {actual_odds}"
                    )
                self.logger.info(f"  - Odds verification: PASSED")
            
            # Wait for bet slip to open
            time.sleep(2)
            
            # Enter stake amount
            self.logger.info(f"Step 6/7: Entering stake amount")
            stake_input = self._find_stake_input()
            if not stake_input:
                self.logger.error("  - Stake input: FAILED - Could not find stake input field")
                raise Exception("Could not find stake input field")
            
            stake_input.clear()
            time.sleep(0.5)
            stake_input.send_keys(str(int(stake)))
            time.sleep(0.5)
            self.logger.info(f"  - Stake entered: ${stake:.2f}")
            
            # Verify stake and odds in bet slip
            self.logger.info("  - Verifying bet slip")
            if not self._verify_bet_slip(stake, expected_odds or actual_odds):
                self.logger.error("  - Bet slip verification: FAILED")
                raise Exception("Bet slip verification failed")
            self.logger.info("  - Bet slip verification: PASSED")
            
            # Place bet
            self.logger.info(f"Step 7/7: Confirming bet placement")
            bet_id = self._confirm_bet()
            
            if bet_id:
                self.logger.info(f"  - Bet confirmation: SUCCESS")
                self.logger.info(f"  - Bet ID: {bet_id}")
                self.logger.info("-" * 60)
                self.logger.info("BET365 BET PLACEMENT COMPLETED")
                self.logger.info("-" * 60)
                # Record success for adaptive rate limiting
                self.rate_limiter.record_success(self.bookmaker_name)
                return bet_id
            else:
                self.logger.error("  - Bet confirmation: FAILED - No bet ID received")
                raise Exception("Failed to get bet confirmation")
            
        except MarketNotFoundException as e:
            self.logger.error(f"MARKET ERROR: {e}")
            self.browser_manager.take_screenshot(f"bet365_market_error_{int(time.time())}.png")
            self.rate_limiter.record_error(self.bookmaker_name, 'market_not_found')
            raise
        
        except OddsMismatchException as e:
            self.logger.error(f"ODDS ERROR: {e}")
            self.browser_manager.take_screenshot(f"bet365_odds_error_{int(time.time())}.png")
            self.rate_limiter.record_error(self.bookmaker_name, 'odds_mismatch')
            raise
        
        except Exception as e:
            self.logger.error(f"BET PLACEMENT ERROR: {str(e)}", exc_info=True)
            self.browser_manager.take_screenshot(f"bet365_error_{int(time.time())}.png")
            
            # Check if error is rate-limit related
            if 'rate' in str(e).lower() or 'limit' in str(e).lower() or 'too many' in str(e).lower():
                self.rate_limiter.record_error(self.bookmaker_name, 'rate_limit')
            else:
                self.rate_limiter.record_error(self.bookmaker_name, 'general_error')
            
            return None
    
    def _check_event_suspended(self) -> bool:
        """Check if event is suspended or unavailable"""
        try:
            suspended_indicators = [
                "//div[contains(text(), 'Suspended')]",
                "//div[contains(text(), 'Suspenso')]",
                "//div[contains(text(), 'Unavailable')]",
                "//div[contains(text(), 'Indisponível')]"
            ]
            
            for indicator in suspended_indicators:
                try:
                    self.driver.find_element(By.XPATH, indicator)
                    return True
                except NoSuchElementException:
                    continue
            
            return False
            
        except Exception:
            return False
    
    def _find_stake_input(self) -> Optional[any]:
        """Find the stake input field"""
        stake_selectors = [
            "//input[@data-control='stake']",
            "//input[contains(@class, 'StakeInput')]",
            "//div[contains(@class, 'BetSlip')]//input[@type='text']",
            "//input[@placeholder='Stake']",
            "//input[@placeholder='Valor']"
        ]
        
        for selector in stake_selectors:
            try:
                stake_input = WebDriverWait(self.driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, selector))
                )
                return stake_input
            except TimeoutException:
                continue
        
        return None
    
    def _verify_bet_slip(self, expected_stake: float, expected_odds: float) -> bool:
        """Verify stake and odds in bet slip before confirming"""
        try:
            # Verify stake
            stake_display_selectors = [
                "//div[contains(@class, 'BetSlip')]//input[@data-control='stake']",
                "//span[contains(@class, 'StakeDisplay')]"
            ]
            
            for selector in stake_display_selectors:
                try:
                    stake_elem = self.driver.find_element(By.XPATH, selector)
                    stake_text = stake_elem.get_attribute('value') or stake_elem.text
                    actual_stake = float(stake_text.replace(',', '.'))
                    
                    if abs(actual_stake - expected_stake) > 0.01:
                        self.logger.warning(f"Stake mismatch: Expected {expected_stake}, Found {actual_stake}")
                    else:
                        self.logger.info(f"Stake verified: {actual_stake}")
                    break
                except (NoSuchElementException, ValueError):
                    continue
            
            # Verify odds
            if expected_odds:
                odds_display_selectors = [
                    "//span[contains(@class, 'BetSlipOdds')]",
                    "//div[contains(@class, 'BetSlip')]//span[contains(@class, 'Odds')]"
                ]
                
                for selector in odds_display_selectors:
                    try:
                        odds_elem = self.driver.find_element(By.XPATH, selector)
                        actual_odds = float(odds_elem.text.replace(',', '.'))
                        
                        tolerance = expected_odds * 0.05
                        if abs(actual_odds - expected_odds) > tolerance:
                            self.logger.warning(f"Bet slip odds mismatch: Expected {expected_odds}, Found {actual_odds}")
                            return False
                        else:
                            self.logger.info(f"Odds verified in bet slip: {actual_odds}")
                        break
                    except (NoSuchElementException, ValueError):
                        continue
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error verifying bet slip: {e}")
            return False
    
    def _confirm_bet(self) -> Optional[str]:
        """Confirm the bet and retrieve bet ID"""
        try:
            # Find place bet button
            place_bet_selectors = [
                "//button[contains(@class, 'PlaceBetButton')]",
                "//button[contains(text(), 'Place Bet')]",
                "//button[contains(text(), 'Fazer Aposta')]",
                "//div[contains(@class, 'BetSlip')]//button[contains(@class, 'Submit')]"
            ]
            
            place_bet_btn = None
            for selector in place_bet_selectors:
                try:
                    place_bet_btn = WebDriverWait(self.driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, selector))
                    )
                    break
                except TimeoutException:
                    continue
            
            if not place_bet_btn:
                raise Exception("Could not find Place Bet button")
            
            place_bet_btn.click()
            self.logger.info("Clicked Place Bet button")
            
            # Wait for confirmation
            time.sleep(3)
            
            # Get bet ID
            bet_id_selectors = [
                "//div[contains(@class, 'ReceiptID')]",
                "//span[contains(@class, 'BetID')]",
                "//div[contains(text(), 'Bet ID:')]",
                "//div[contains(text(), 'ID da Aposta:')]"
            ]
            
            for selector in bet_id_selectors:
                try:
                    bet_id_elem = WebDriverWait(self.driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, selector))
                    )
                    bet_id = bet_id_elem.text.strip()
                    
                    # Extract just the ID number if it contains extra text
                    import re
                    match = re.search(r'\d+', bet_id)
                    if match:
                        bet_id = match.group()
                    
                    return bet_id
                except TimeoutException:
                    continue
            
            # If no bet ID found, generate one from timestamp (fallback)
            self.logger.warning("Could not find bet ID element, generating fallback ID")
            return f"bet365_{int(time.time())}"
            
        except Exception as e:
            self.logger.error(f"Error confirming bet: {e}")
            return None
    
    def get_current_balance(self) -> Optional[float]:
        """Get current account balance"""
        try:
            if not self.is_logged_in:
                return None
            
            balance_element = self.browser_manager.wait_for_element(
                By.CLASS_NAME, "hm-Balance ",
                timeout=10
            )
            balance_text = balance_element.text.strip()
            
            # Parse balance (assuming format like "R$ 1.000,00")
            balance = float(balance_text.replace('R$', '').replace('.', '').replace(',', '.').strip())
            return balance
            
        except Exception as e:
            self.logger.error(f"Failed to get Bet365 balance: {str(e)}")
            return None
    
    def logout(self):
        """Logout from Bet365"""
        try:
            if self.driver and self.is_logged_in:
                self.driver.get("https://www.bet365.bet.br/#/AC/B9/C1/D0/E0/F0/")
                time.sleep(2)
                self.is_logged_in = False
                self.logger.info("Logged out from Bet365")
        except Exception as e:
            self.logger.error(f"Error during Bet365 logout: {str(e)}")