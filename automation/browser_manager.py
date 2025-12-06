from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
import logging
import time
import os
import platform
from webdriver_manager.chrome import ChromeDriverManager

class BrowserManager:
    def __init__(self, headless: bool = True):
        self.headless = headless
        self.driver = None
        self.logger = logging.getLogger(__name__)
        self.is_ubuntu = 'ubuntu' in platform.platform().lower() or 'linux' in platform.platform().lower()
    
    def create_driver(self) -> webdriver.Chrome:
        """
        Create and configure Chrome driver
        Compatible with Ubuntu 22.04 and headless operation
        """
        chrome_options = Options()
        
        # Headless mode
        if self.headless:
            chrome_options.add_argument("--headless=new")  # Use new headless mode
            self.logger.info("Running in headless mode")
        
        # Essential options for stability
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # Ubuntu-specific options
        if self.is_ubuntu:
            chrome_options.add_argument("--disable-software-rasterizer")
            chrome_options.add_argument("--disable-extensions")
            chrome_options.add_argument("--disable-logging")
            chrome_options.add_argument("--disable-login-animations")
            chrome_options.add_argument("--disable-notifications")
            chrome_options.add_argument("--single-process")  # Helps with memory on Ubuntu
            self.logger.info("Applied Ubuntu-specific Chrome options")
        
        # User agent to appear more human-like
        chrome_options.add_argument(
            "user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        # Disable images for faster loading
        prefs = {
            "profile.managed_default_content_settings.images": 2,
            "profile.default_content_setting_values.notifications": 2,
            "profile.default_content_setting_values.media_stream": 2
        }
        chrome_options.add_experimental_option("prefs", prefs)
        
        try:
            # Install ChromeDriver
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # Hide webdriver detection
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            driver.execute_cdp_cmd('Network.setUserAgentOverride', {
                "userAgent": driver.execute_script("return navigator.userAgent").replace('Headless', '')
            })
            
            # Set page load timeout
            driver.set_page_load_timeout(60)
            
            self.driver = driver
            self.logger.info(f"Chrome driver created successfully (Platform: {platform.platform()})")
            return driver
            
        except Exception as e:
            self.logger.error(f"Failed to create driver: {str(e)}")
            raise
    
    def wait_for_element(self, by, value, timeout: int = 30):
        """Wait for element to be present and visible"""
        try:
            return WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((by, value))
            )
        except TimeoutException:
            self.logger.warning(f"Element not found: {value} within {timeout} seconds")
            raise
    
    def wait_for_element_clickable(self, by, value, timeout: int = 30):
        """Wait for element to be clickable"""
        try:
            return WebDriverWait(self.driver, timeout).until(
                EC.element_to_be_clickable((by, value))
            )
        except TimeoutException:
            self.logger.warning(f"Element not clickable: {value} within {timeout} seconds")
            raise
    
    def take_screenshot(self, filename: str):
        """Take screenshot for debugging"""
        try:
            self.driver.save_screenshot(f"screenshots/{filename}")
            self.logger.info(f"Screenshot saved: {filename}")
        except Exception as e:
            self.logger.error(f"Failed to take screenshot: {str(e)}")
    
    def close_driver(self):
        """Close the browser driver"""
        if self.driver:
            try:
                self.driver.quit()
                self.logger.info("Browser driver closed")
            except Exception as e:
                self.logger.error(f"Error closing driver: {str(e)}")