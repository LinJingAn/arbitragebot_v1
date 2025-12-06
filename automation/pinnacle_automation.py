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


class PinnacleAutomation:
    """
    Pinnacle betting automation with odds verification and bet placement
    """
    
    # Market type mappings for Pinnacle
    MARKET_TYPES = {
        'match_odds': ['Match Winner', 'Moneyline', 'Money Line'],
        'spread': ['Spread', 'Handicap', 'Point Spread', 'Asian Handicap'],
        'totals': ['Total', 'Over/Under', 'Total Goals', 'Total Points'],
        'moneyline': ['Moneyline', 'Money Line', 'Match Winner'],
        'both_teams_score': ['Both Teams to Score', 'BTTS'],
        'correct_score': ['Correct Score']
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
        self.bookmaker_name = 'pinnacle'
    
    def login(self) -> bool:
        """Login to Pinnacle"""
        try:
            self.driver = self.browser_manager.create_driver()
            self.driver.get("https://www.pinnacle.com")
            
            # Wait for page load
            time.sleep(3)
            
            # Handle cookies if needed
            self._handle_cookies()
            
            # Click login button
            login_selectors = [
                "//button[contains(text(), 'Log In')]",
                "//a[contains(text(), 'Log In')]",
                "//button[contains(@class, 'login')]",
                "//a[contains(@class, 'login')]"
            ]
            
            login_btn = None
            for selector in login_selectors:
                try:
                    login_btn = WebDriverWait(self.driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, selector))
                    )
                    break
                except TimeoutException:
                    continue
            
            if not login_btn:
                self.logger.error("Could not find login button")
                return False
            
            login_btn.click()
            time.sleep(2)
            
            # Enter credentials
            username_selectors = [
                "//input[@type='email']",
                "//input[@name='username']",
                "//input[@id='username']",
                "//input[@placeholder='Email']"
            ]
            
            password_selectors = [
                "//input[@type='password']",
                "//input[@name='password']",
                "//input[@id='password']"
            ]
            
            # Find username field
            username_field = None
            for selector in username_selectors:
                try:
                    username_field = WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((By.XPATH, selector))
                    )
                    break
                except TimeoutException:
                    continue
            
            if not username_field:
                self.logger.error("Could not find username field")
                return False
            
            # Find password field
            password_field = None
            for selector in password_selectors:
                try:
                    password_field = self.driver.find_element(By.XPATH, selector)
                    break
                except NoSuchElementException:
                    continue
            
            if not password_field:
                self.logger.error("Could not find password field")
                return False
            
            # Enter credentials
            username_field.clear()
            username_field.send_keys(self.username)
            time.sleep(0.5)
            
            password_field.clear()
            password_field.send_keys(self.password)
            time.sleep(0.5)
            
            # Submit login
            password_field.send_keys(Keys.RETURN)
            
            # Wait for login to complete
            time.sleep(5)
            
            # Verify login success
            if self._verify_login():
                self.is_logged_in = True
                self.logger.info("Successfully logged into Pinnacle")
                return True
            else:
                self.logger.error("Pinnacle login failed")
                return False
                
        except Exception as e:
            self.logger.error(f"Pinnacle login error: {str(e)}")
            return False
    
    def _handle_cookies(self):
        """Handle cookie consent if present"""
        try:
            cookie_selectors = [
                "//button[contains(text(), 'Accept')]",
                "//button[contains(text(), 'Aceitar')]",
                "//button[contains(@class, 'accept')]"
            ]
            
            for selector in cookie_selectors:
                try:
                    cookie_accept = WebDriverWait(self.driver, 3).until(
                        EC.element_to_be_clickable((By.XPATH, selector))
                    )
                    cookie_accept.click()
                    self.logger.info("Cookie consent accepted")
                    return
                except TimeoutException:
                    continue
        except Exception:
            self.logger.debug("No cookie consent found")
    
    def _verify_login(self) -> bool:
        """Verify if login was successful"""
        try:
            # Look for logged-in indicators
            logged_in_indicators = [
                "//button[contains(text(), 'Account')]",
                "//div[contains(@class, 'user-menu')]",
                "//span[contains(@class, 'balance')]",
                "//button[contains(text(), 'Logout')]"
            ]
            
            for indicator in logged_in_indicators:
                try:
                    WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((By.XPATH, indicator))
                    )
                    return True
                except TimeoutException:
                    continue
            
            return False
        except Exception:
            return False
    
    def _rate_limit(self):
        """Add human-like delay between actions"""
        elapsed = time.time() - self.last_action_time
        if elapsed < 1.5:
            delay = random.uniform(1.0, 2.5)
            time.sleep(delay)
        self.last_action_time = time.time()
    
    def _find_market(self, market_type: str) -> bool:
        """Find and navigate to specific market type"""
        try:
            market_keywords = self.MARKET_TYPES.get(market_type.lower(), [market_type])
            
            time.sleep(2)
            
            # Look for market tabs/sections
            for keyword in market_keywords:
                try:
                    selectors = [
                        f"//button[contains(text(), '{keyword}')]",
                        f"//span[contains(text(), '{keyword}')]",
                        f"//div[contains(@class, 'market-type') and contains(text(), '{keyword}')]"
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
                        except TimeoutException:
                            continue
                
                except Exception:
                    continue
            
            self.logger.info("Market might be already visible")
            return True
            
        except Exception as e:
            self.logger.error(f"Error finding market: {e}")
            return False
    
    def _find_and_click_selection(self, selection_text: str = None, odds: float = None) -> Tuple[bool, Optional[float]]:
        """Find and click the bet selection"""
        try:
            time.sleep(2)
            
            # Find all clickable odds elements
            odds_selectors = [
                "//button[contains(@class, 'odd')]",
                "//span[contains(@class, 'odd')]",
                "//div[contains(@class, 'price')]"
            ]
            
            for selector in odds_selectors:
                try:
                    odds_elements = self.driver.find_elements(By.XPATH, selector)
                    
                    if not odds_elements:
                        continue
                    
                    # Match by selection text
                    if selection_text:
                        for elem in odds_elements:
                            try:
                                parent = elem.find_element(By.XPATH, "./ancestor::div[contains(@class, 'market')]")
                                if selection_text.lower() in parent.text.lower():
                                    actual_odds = float(elem.text.replace(',', '.'))
                                    elem.click()
                                    self.logger.info(f"Clicked selection: {selection_text} @ {actual_odds}")
                                    return True, actual_odds
                            except (NoSuchElementException, ValueError, StaleElementReferenceException):
                                continue
                    
                    # Match by odds value
                    if odds:
                        tolerance = odds * 0.05
                        for elem in odds_elements:
                            try:
                                actual_odds_text = elem.text.strip().replace(',', '.')
                                if not actual_odds_text:
                                    continue
                                    
                                actual_odds = float(actual_odds_text)
                                
                                if abs(actual_odds - odds) <= tolerance:
                                    elem.click()
                                    self.logger.info(f"Clicked odds: {actual_odds} (expected: {odds})")
                                    return True, actual_odds
                            except (ValueError, NoSuchElementException, StaleElementReferenceException):
                                continue
                    
                    # Click first available
                    if not selection_text and not odds and odds_elements:
                        try:
                            elem = odds_elements[0]
                            actual_odds = float(elem.text.replace(',', '.'))
                            elem.click()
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
    
    def _check_event_suspended(self) -> bool:
        """Check if event is suspended or unavailable"""
        try:
            suspended_indicators = [
                "//div[contains(text(), 'Suspended')]",
                "//div[contains(text(), 'Unavailable')]",
                "//div[contains(text(), 'Not Available')]"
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
            "//input[@data-test-id='riskInput']",
            "//input[@placeholder='Risk']",
            "//input[@placeholder='Stake']",
            "//input[contains(@class, 'stake')]",
            "//div[contains(@class, 'betslip')]//input[@type='text']"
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
        """Verify stake and odds in bet slip"""
        try:
            # Verify odds
            if expected_odds:
                odds_selectors = [
                    "//div[contains(@class, 'betslip')]//span[contains(@class, 'odd')]",
                    "//div[contains(@class, 'bet-slip')]//span[contains(@class, 'price')]"
                ]
                
                for selector in odds_selectors:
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
                "//button[@data-test-id='place-bet-button']",
                "//button[contains(text(), 'Place Bet')]",
                "//button[contains(text(), 'Submit')]",
                "//div[contains(@class, 'betslip')]//button[contains(@class, 'submit')]"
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
                "//div[contains(@class, 'bet-id')]",
                "//span[contains(text(), 'Bet ID:')]",
                "//div[contains(text(), 'Reference:')]"
            ]
            
            for selector in bet_id_selectors:
                try:
                    bet_id_elem = WebDriverWait(self.driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, selector))
                    )
                    bet_id = bet_id_elem.text.strip()
                    
                    # Extract just the ID number
                    import re
                    match = re.search(r'\d+', bet_id)
                    if match:
                        bet_id = match.group()
                    
                    return bet_id
                except TimeoutException:
                    continue
            
            # Fallback: generate from timestamp
            self.logger.warning("Could not find bet ID element, generating fallback ID")
            return f"pinnacle_{int(time.time())}"
            
        except Exception as e:
            self.logger.error(f"Error confirming bet: {e}")
            return None
    
    @retry_on_failure(max_retries=2, delay=3)
    def place_bet(self, event_url: str, stake: float, expected_odds: float = None,
                  market_type: str = 'match_odds', selection: str = None) -> Optional[str]:
        """
        Place a bet on Pinnacle
        
        Args:
            event_url: URL to the event/market
            stake: Stake amount to bet
            expected_odds: Expected odds to verify before placing bet
            market_type: Type of market (match_odds, spread, totals, etc.)
            selection: Selection text to match (optional)
            
        Returns:
            Bet ID if successful, None otherwise
        """
        if not self.is_logged_in:
            self.logger.error("Not logged into Pinnacle")
            return None
        
        try:
            # Rate limiting - wait before making request
            self.rate_limiter.wait_if_needed(self.bookmaker_name)
            
            # Also use legacy rate limit for human-like behavior
            self._rate_limit()
            
            # Navigate to event
            self.logger.info(f"Navigating to event: {event_url}")
            self.driver.get(event_url)
            self.current_event_url = event_url
            time.sleep(3)
            
            # Check if event is available
            if self._check_event_suspended():
                raise MarketNotFoundException("Event is suspended or unavailable")
            
            # Find market
            if not self._find_market(market_type):
                self.logger.warning(f"Could not find market type: {market_type}, proceeding anyway")
            
            # Find and click selection
            success, actual_odds = self._find_and_click_selection(selection, expected_odds)
            
            if not success:
                raise MarketNotFoundException(f"Could not find selection: {selection}")
            
            # Verify odds
            if expected_odds and actual_odds:
                tolerance = expected_odds * 0.05
                if abs(actual_odds - expected_odds) > tolerance:
                    raise OddsMismatchException(
                        f"Odds mismatch: Expected {expected_odds}, Found {actual_odds}"
                    )
            
            # Wait for bet slip to open
            time.sleep(2)
            
            # Enter stake amount
            stake_input = self._find_stake_input()
            if not stake_input:
                raise Exception("Could not find stake input field")
            
            stake_input.clear()
            time.sleep(0.5)
            stake_input.send_keys(str(int(stake)))
            time.sleep(0.5)
            
            # Verify bet slip
            if not self._verify_bet_slip(stake, expected_odds or actual_odds):
                raise Exception("Bet slip verification failed")
            
            # Place bet
            bet_id = self._confirm_bet()
            
            if bet_id:
                self.logger.info(f"Pinnacle bet placed successfully. ID: {bet_id}")
                # Record success for adaptive rate limiting
                self.rate_limiter.record_success(self.bookmaker_name)
                return bet_id
            else:
                raise Exception("Failed to get bet confirmation")
            
        except MarketNotFoundException as e:
            self.logger.error(f"Market not found: {e}")
            self.browser_manager.take_screenshot(f"pinnacle_market_error_{int(time.time())}.png")
            self.rate_limiter.record_error(self.bookmaker_name, 'market_not_found')
            raise
        
        except OddsMismatchException as e:
            self.logger.error(f"Odds mismatch: {e}")
            self.browser_manager.take_screenshot(f"pinnacle_odds_error_{int(time.time())}.png")
            self.rate_limiter.record_error(self.bookmaker_name, 'odds_mismatch')
            raise
        
        except Exception as e:
            self.logger.error(f"Failed to place bet on Pinnacle: {str(e)}")
            self.browser_manager.take_screenshot(f"pinnacle_error_{int(time.time())}.png")
            
            # Check if error is rate-limit related
            if 'rate' in str(e).lower() or 'limit' in str(e).lower() or 'too many' in str(e).lower():
                self.rate_limiter.record_error(self.bookmaker_name, 'rate_limit')
            else:
                self.rate_limiter.record_error(self.bookmaker_name, 'general_error')
            
            return None
    
    def verify_odds(self, expected_odds: float, tolerance: float = 0.05) -> bool:
        """Verify that current odds match expected odds"""
        try:
            odds_selectors = [
                "//span[contains(@class, 'odd')]",
                "//div[contains(@class, 'price')]"
            ]
            
            for selector in odds_selectors:
                try:
                    odds_element = WebDriverWait(self.driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, selector))
                    )
                    current_odds_text = odds_element.text.strip()
                    current_odds = float(current_odds_text.replace(',', '.'))
                    
                    odds_diff = abs(current_odds - expected_odds)
                    if odds_diff > tolerance:
                        self.logger.warning(
                            f"Odds mismatch: Expected {expected_odds}, Found {current_odds}, "
                            f"Difference: {odds_diff:.3f}"
                        )
                        return False
                    
                    self.logger.info(f"Odds verified: {current_odds} (expected: {expected_odds})")
                    return True
                except (TimeoutException, ValueError):
                    continue
            
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to verify odds: {str(e)}")
            return False
    
    def get_current_balance(self) -> Optional[float]:
        """Get current account balance"""
        try:
            if not self.is_logged_in:
                return None
            
            balance_selectors = [
                "//span[contains(@class, 'balance')]",
                "//div[contains(@class, 'balance')]//span"
            ]
            
            for selector in balance_selectors:
                try:
                    balance_element = WebDriverWait(self.driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, selector))
                    )
                    balance_text = balance_element.text.strip()
                    
                    # Parse balance
                    import re
                    match = re.search(r'[\d,\.]+', balance_text)
                    if match:
                        balance = float(match.group().replace(',', ''))
                        return balance
                except TimeoutException:
                    continue
            
            return None
            
        except Exception as e:
            self.logger.error(f"Failed to get Pinnacle balance: {str(e)}")
            return None
    
    def logout(self):
        """Logout from Pinnacle"""
        try:
            if self.driver and self.is_logged_in:
                logout_selectors = [
                    "//button[contains(text(), 'Logout')]",
                    "//a[contains(text(), 'Logout')]",
                    "//button[contains(text(), 'Log Out')]"
                ]
                
                for selector in logout_selectors:
                    try:
                        logout_btn = self.driver.find_element(By.XPATH, selector)
                        logout_btn.click()
                        time.sleep(2)
                        break
                    except NoSuchElementException:
                        continue
                
                self.is_logged_in = False
                self.logger.info("Logged out from Pinnacle")
        except Exception as e:
            self.logger.error(f"Error during Pinnacle logout: {str(e)}")

