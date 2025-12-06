"""
Rate Limiter - Controls request rate to avoid detection and bans
"""
import time
import random
import logging
from typing import Dict, Optional
from datetime import datetime, timedelta
from collections import deque


class RateLimiter:
    """
    Rate limiter with multiple strategies to avoid bot detection
    """
    
    def __init__(self, 
                 requests_per_minute: int = 10,
                 requests_per_hour: int = 100,
                 min_delay: float = 1.0,
                 max_delay: float = 3.0):
        """
        Initialize rate limiter
        
        Args:
            requests_per_minute: Maximum requests per minute
            requests_per_hour: Maximum requests per hour
            min_delay: Minimum delay between requests in seconds
            max_delay: Maximum delay between requests in seconds
        """
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        self.min_delay = min_delay
        self.max_delay = max_delay
        
        self.logger = logging.getLogger(__name__)
        
        # Track requests per bookmaker
        self.request_history: Dict[str, deque] = {}
        self.last_request_time: Dict[str, float] = {}
        
        # Bookmaker-specific limits
        self.bookmaker_limits = {
            'bet365': {
                'requests_per_minute': 8,
                'requests_per_hour': 80,
                'min_delay': 2.0,
                'max_delay': 4.0
            },
            'pinnacle': {
                'requests_per_minute': 12,
                'requests_per_hour': 120,
                'min_delay': 1.0,
                'max_delay': 2.5
            }
        }
    
    def wait_if_needed(self, bookmaker: str = 'default'):
        """
        Wait if rate limit is exceeded
        
        Args:
            bookmaker: Bookmaker name (for specific rate limits)
        """
        # Initialize history for this bookmaker if needed
        if bookmaker not in self.request_history:
            self.request_history[bookmaker] = deque()
            self.last_request_time[bookmaker] = 0
        
        # Get limits for this bookmaker
        limits = self.bookmaker_limits.get(bookmaker, {
            'requests_per_minute': self.requests_per_minute,
            'requests_per_hour': self.requests_per_hour,
            'min_delay': self.min_delay,
            'max_delay': self.max_delay
        })
        
        current_time = time.time()
        history = self.request_history[bookmaker]
        
        # Clean old history (older than 1 hour)
        cutoff_time = current_time - 3600
        while history and history[0] < cutoff_time:
            history.popleft()
        
        # Check minute limit
        minute_cutoff = current_time - 60
        requests_in_last_minute = sum(1 for t in history if t > minute_cutoff)
        
        if requests_in_last_minute >= limits['requests_per_minute']:
            wait_time = 60 - (current_time - history[-limits['requests_per_minute']])
            if wait_time > 0:
                self.logger.info(f"Rate limit reached for {bookmaker} (minute), waiting {wait_time:.1f}s")
                time.sleep(wait_time + random.uniform(0.5, 1.5))
        
        # Check hour limit
        if len(history) >= limits['requests_per_hour']:
            wait_time = 3600 - (current_time - history[0])
            if wait_time > 0:
                self.logger.warning(f"Hourly rate limit reached for {bookmaker}, waiting {wait_time/60:.1f}m")
                time.sleep(wait_time + random.uniform(1, 5))
        
        # Enforce minimum delay between requests
        last_request = self.last_request_time[bookmaker]
        if last_request > 0:
            elapsed = current_time - last_request
            min_delay = limits['min_delay']
            
            if elapsed < min_delay:
                wait_time = min_delay - elapsed
                time.sleep(wait_time)
        
        # Add random human-like delay
        random_delay = random.uniform(limits['min_delay'], limits['max_delay'])
        time.sleep(random_delay)
        
        # Record this request
        self.request_history[bookmaker].append(time.time())
        self.last_request_time[bookmaker] = time.time()
    
    def get_stats(self, bookmaker: str = 'default') -> Dict:
        """
        Get rate limit statistics for a bookmaker
        
        Args:
            bookmaker: Bookmaker name
            
        Returns:
            Dictionary with statistics
        """
        if bookmaker not in self.request_history:
            return {
                'requests_in_last_minute': 0,
                'requests_in_last_hour': 0,
                'time_since_last_request': 0
            }
        
        current_time = time.time()
        history = self.request_history[bookmaker]
        
        minute_cutoff = current_time - 60
        requests_in_last_minute = sum(1 for t in history if t > minute_cutoff)
        requests_in_last_hour = len(history)
        
        time_since_last = current_time - self.last_request_time.get(bookmaker, 0)
        
        return {
            'requests_in_last_minute': requests_in_last_minute,
            'requests_in_last_hour': requests_in_last_hour,
            'time_since_last_request': time_since_last
        }
    
    def reset(self, bookmaker: Optional[str] = None):
        """
        Reset rate limiter for a bookmaker or all
        
        Args:
            bookmaker: Bookmaker to reset, or None for all
        """
        if bookmaker:
            if bookmaker in self.request_history:
                self.request_history[bookmaker].clear()
                self.last_request_time[bookmaker] = 0
                self.logger.info(f"Rate limiter reset for {bookmaker}")
        else:
            self.request_history.clear()
            self.last_request_time.clear()
            self.logger.info("Rate limiter reset for all bookmakers")


class AdaptiveRateLimiter(RateLimiter):
    """
    Adaptive rate limiter that adjusts based on errors
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.error_counts: Dict[str, int] = {}
        self.slowdown_factors: Dict[str, float] = {}
    
    def record_error(self, bookmaker: str, error_type: str):
        """
        Record an error and adjust rate limiting
        
        Args:
            bookmaker: Bookmaker name
            error_type: Type of error ('rate_limit', 'timeout', 'ban', etc.)
        """
        if bookmaker not in self.error_counts:
            self.error_counts[bookmaker] = 0
            self.slowdown_factors[bookmaker] = 1.0
        
        self.error_counts[bookmaker] += 1
        
        # Adjust slowdown based on error type
        if 'rate' in error_type.lower() or 'limit' in error_type.lower():
            self.slowdown_factors[bookmaker] *= 1.5
            self.logger.warning(f"Increasing rate limit slowdown for {bookmaker} to {self.slowdown_factors[bookmaker]:.1f}x")
        
        elif 'ban' in error_type.lower() or 'blocked' in error_type.lower():
            self.slowdown_factors[bookmaker] *= 2.0
            self.logger.critical(f"Severe rate limit violation for {bookmaker}, slowdown: {self.slowdown_factors[bookmaker]:.1f}x")
        
        # Cap slowdown factor
        self.slowdown_factors[bookmaker] = min(self.slowdown_factors[bookmaker], 5.0)
    
    def record_success(self, bookmaker: str):
        """
        Record a successful request and gradually reduce slowdown
        
        Args:
            bookmaker: Bookmaker name
        """
        if bookmaker in self.slowdown_factors and self.slowdown_factors[bookmaker] > 1.0:
            self.slowdown_factors[bookmaker] = max(1.0, self.slowdown_factors[bookmaker] * 0.95)
            
            if self.error_counts.get(bookmaker, 0) > 0:
                self.error_counts[bookmaker] = max(0, self.error_counts[bookmaker] - 1)
    
    def wait_if_needed(self, bookmaker: str = 'default'):
        """Wait with adaptive slowdown applied"""
        # Apply slowdown factor
        slowdown = self.slowdown_factors.get(bookmaker, 1.0)
        
        if slowdown > 1.0:
            self.logger.debug(f"Applying {slowdown:.1f}x slowdown for {bookmaker}")
            original_limits = self.bookmaker_limits.get(bookmaker, {})
            
            # Temporarily adjust limits
            if bookmaker in self.bookmaker_limits:
                self.bookmaker_limits[bookmaker]['min_delay'] *= slowdown
                self.bookmaker_limits[bookmaker]['max_delay'] *= slowdown
        
        # Call parent wait method
        super().wait_if_needed(bookmaker)
        
        # Restore original limits
        if slowdown > 1.0 and bookmaker in self.bookmaker_limits:
            original_limits = self.bookmaker_limits.get(bookmaker, {})
            if 'min_delay' in original_limits:
                self.bookmaker_limits[bookmaker]['min_delay'] /= slowdown
                self.bookmaker_limits[bookmaker]['max_delay'] /= slowdown

