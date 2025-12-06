import logging
import time
from functools import wraps
from typing import Any, Callable, Optional
from enum import Enum

logger = logging.getLogger(__name__)


class ErrorSeverity(Enum):
    """Error severity levels"""
    CRITICAL = "critical"  # Stop bot immediately
    HIGH = "high"  # Skip opportunity, continue
    MEDIUM = "medium"  # Retry, then skip
    LOW = "low"  # Log and continue


class ArbitrageError(Exception):
    """Base exception for arbitrage-specific errors"""
    def __init__(self, message: str, severity: ErrorSeverity = ErrorSeverity.MEDIUM):
        self.message = message
        self.severity = severity
        super().__init__(self.message)


class MarketSuspendedError(ArbitrageError):
    """Market is suspended or unavailable"""
    def __init__(self, message: str = "Market is suspended"):
        super().__init__(message, ErrorSeverity.HIGH)


class OddsDriftError(ArbitrageError):
    """Odds have drifted beyond acceptable tolerance"""
    def __init__(self, expected: float, actual: float, tolerance: float):
        message = f"Odds drift: expected {expected}, got {actual}, tolerance {tolerance}"
        super().__init__(message, ErrorSeverity.MEDIUM)
        self.expected = expected
        self.actual = actual
        self.tolerance = tolerance


class InsufficientBalanceError(ArbitrageError):
    """Insufficient balance to place bet"""
    def __init__(self, required: float, available: float):
        message = f"Insufficient balance: need {required}, have {available}"
        super().__init__(message, ErrorSeverity.HIGH)


class BetPlacementError(ArbitrageError):
    """Failed to place bet"""
    def __init__(self, bookmaker: str, reason: str):
        message = f"Bet placement failed on {bookmaker}: {reason}"
        super().__init__(message, ErrorSeverity.HIGH)
        self.bookmaker = bookmaker


class LoginError(ArbitrageError):
    """Login failed"""
    def __init__(self, bookmaker: str):
        message = f"Login failed for {bookmaker}"
        super().__init__(message, ErrorSeverity.CRITICAL)


def retry_on_failure(max_retries: int = 3, delay: int = 2, exceptions: tuple = (Exception,), 
                     backoff: bool = True):
    """
    Decorator for retrying functions on failure with exponential backoff
    
    Args:
        max_retries: Maximum number of retry attempts
        delay: Initial delay between retries in seconds
        exceptions: Tuple of exceptions to catch
        backoff: Use exponential backoff if True
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    # Check if error is retryable
                    if isinstance(e, ArbitrageError):
                        if e.severity == ErrorSeverity.CRITICAL:
                            logger.critical(f"{func.__name__}: Critical error - {e.message}")
                            raise e
                        elif e.severity == ErrorSeverity.HIGH:
                            logger.error(f"{func.__name__}: High severity error - {e.message}")
                            if attempt >= max_retries:
                                raise e
                    
                    if attempt < max_retries:
                        if backoff:
                            wait_time = delay * (2 ** attempt)  # Exponential backoff
                        else:
                            wait_time = delay
                        
                        logger.warning(
                            f"Attempt {attempt + 1}/{max_retries + 1} failed for {func.__name__}. "
                            f"Retrying in {wait_time}s. Error: {str(e)}"
                        )
                        time.sleep(wait_time)
                    else:
                        logger.error(
                            f"All {max_retries + 1} attempts failed for {func.__name__}. "
                            f"Last error: {str(e)}"
                        )
            
            if last_exception:
                raise last_exception
        return wrapper
    return decorator


def retry_with_odds_check(max_retries: int = 2, delay: int = 2, max_drift_percent: float = 5.0):
    """
    Retry decorator specifically for odds drift scenarios
    Will recalculate stakes if odds change but still profitable
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except OddsDriftError as e:
                    if attempt < max_retries:
                        drift_percent = abs(e.actual - e.expected) / e.expected * 100
                        
                        if drift_percent <= max_drift_percent:
                            logger.info(
                                f"Odds drift {drift_percent:.2f}% within acceptable range. "
                                f"Recalculating and retrying..."
                            )
                            # Update kwargs with new odds if provided
                            if 'expected_odds' in kwargs:
                                kwargs['expected_odds'] = e.actual
                            time.sleep(delay)
                            continue
                        else:
                            logger.error(
                                f"Odds drift {drift_percent:.2f}% exceeds maximum {max_drift_percent}%. "
                                f"Aborting."
                            )
                            raise e
                    else:
                        raise e
                except Exception as e:
                    if attempt < max_retries:
                        logger.warning(f"Retry attempt {attempt + 1}/{max_retries + 1}. Error: {e}")
                        time.sleep(delay * (attempt + 1))
                    else:
                        raise e
        return wrapper
    return decorator


class ErrorHandler:
    """Centralized error handling for arbitrage bot"""
    
    def __init__(self):
        self.error_counts = {}
        self.max_errors_per_type = 10
    
    def handle_error(self, error: Exception, context: str = "") -> ErrorSeverity:
        """
        Handle errors with context and return severity
        
        Returns:
            ErrorSeverity indicating how to handle the error
        """
        error_type = type(error).__name__
        
        # Track error counts
        self.error_counts[error_type] = self.error_counts.get(error_type, 0) + 1
        
        error_msg = f"Error in {context}: {str(error)}" if context else str(error)
        
        # Handle arbitrage-specific errors
        if isinstance(error, ArbitrageError):
            self._log_by_severity(error.severity, error_msg)
            return error.severity
        
        # Handle common error types
        if "login" in context.lower() or "authentication" in str(error).lower():
            logger.critical("Authentication error detected - cannot continue")
            return ErrorSeverity.CRITICAL
        
        elif "suspended" in str(error).lower() or "unavailable" in str(error).lower():
            logger.warning("Market suspended/unavailable - skipping opportunity")
            return ErrorSeverity.HIGH
        
        elif "timeout" in str(error).lower():
            logger.warning("Timeout error - may retry")
            return ErrorSeverity.MEDIUM
        
        elif "element not found" in str(error).lower():
            logger.warning("UI element not found - site structure may have changed")
            return ErrorSeverity.MEDIUM
        
        elif "odds" in str(error).lower() and "mismatch" in str(error).lower():
            logger.warning("Odds mismatch detected - may retry with updated odds")
            return ErrorSeverity.MEDIUM
        
        elif "balance" in str(error).lower() or "insufficient" in str(error).lower():
            logger.error("Insufficient balance - skipping opportunity")
            return ErrorSeverity.HIGH
        
        else:
            logger.error(error_msg)
            return ErrorSeverity.MEDIUM
    
    def _log_by_severity(self, severity: ErrorSeverity, message: str):
        """Log message based on severity level"""
        if severity == ErrorSeverity.CRITICAL:
            logger.critical(message)
        elif severity == ErrorSeverity.HIGH:
            logger.error(message)
        elif severity == ErrorSeverity.MEDIUM:
            logger.warning(message)
        else:
            logger.info(message)
    
    def should_stop_bot(self, error: Exception) -> bool:
        """Determine if bot should stop based on error"""
        if isinstance(error, ArbitrageError):
            return error.severity == ErrorSeverity.CRITICAL
        
        error_type = type(error).__name__
        if self.error_counts.get(error_type, 0) >= self.max_errors_per_type:
            logger.critical(f"Too many errors of type {error_type} - stopping bot")
            return True
        
        return False