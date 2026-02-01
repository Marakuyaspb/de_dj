import csv
import re
import time
import argparse
import sys
import os
from selenium.webdriver.chrome.service import Service
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException, NoSuchElementException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options

# Optional: for reading clipboard
try:
    import pyperclip
    PYPERCLIP_AVAILABLE = True
except ImportError:
    PYPERCLIP_AVAILABLE = False

class DashboardIframeExtractor:
    def __init__(self, url, output_file='iframes.csv', headless=False):
        self.url = url
        self.output_file = output_file
        self.processed_ids = set()
        
        # Setup Chrome options
        options = Options()
        options.add_argument('--remote-debugging-port=9222')

        if headless:
            options.add_argument('--headless')
        options.add_argument('--start-maximized')
        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_argument('--ignore-certificate-errors')
        options.add_argument('--ignore-ssl-errors')
        options.add_argument('--page-load-strategy=normal')
        options.binary_location = '/snap/bin/chromium'
        
        # Remove automation flags
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        
        try:
            # Use WebDriver Manager for automatic ChromeDriver handling
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=options)
            print("Browser initialized successfully")
        except Exception as e:
            print(f"Error initializing Chrome: {e}")
            print("Trying fallback method...")
            self.driver = webdriver.Chrome(options=options)
            
        self.wait = WebDriverWait(self.driver, 10)  # Increased timeout
        self.actions = ActionChains(self.driver)


        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=options)
        
        # Initialize CSV
        with open(self.output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['dashboard_id', 'title', 'iframe_code'])
        
        print(f"Output file: {output_file}")
    
    def run(self):
        try:
            print(f"Navigating to: {self.url}")
            self.driver.get(self.url)
            
            # Wait for page to load completely
            time.sleep(3)
            
            # Check if we actually navigated
            current_url = self.driver.current_url
            print(f"Current URL: {current_url}")
            
            if current_url == "data:," or not current_url.startswith('http'):
                print("ERROR: Navigation failed. Retrying...")
                self.driver.get(self.url)
                time.sleep(3)
                
            print("Waiting for sidebar to load...")
            self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '.DsShellLeftPaneDashboards__List')))
            print("Sidebar found! Starting processing...")
            
            self.process_sidebar_items()
            print("I did it! File iframes.csv is okay")
            
        except Exception as e:
            print(f"Fatal error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            input("Press Enter to close browser...")  # Pause to see errors
            self.driver.quit()
    
    def process_sidebar_items(self):
        iteration = 0
        max_iterations = 100
        
        while iteration < max_iterations:
            try:
                items = self.driver.find_elements(By.CSS_SELECTOR, '.SortableTiles__Item')
                if iteration >= len(items):
                    break
                
                item = items[iteration]
                
                try:
                    topic_element = item.find_element(By.CSS_SELECTOR, '.DsShellLeftPane__Item--Topic')
                    print(f"\n[Item {iteration+1}] Processing TOPIC: {topic_element.text.strip()}")
                    self.process_topic_group(topic_element)
                except NoSuchElementException:
                    self.process_direct_dashboard(item, iteration)
                
                iteration += 1
                
            except StaleElementReferenceException:
                time.sleep(1)
                continue
            except Exception as e:
                print(f"Error on item {iteration}: {e}")
                iteration += 1
    
    def process_topic_group(self, topic_element):
        try:
            topic_title = topic_element.find_element(By.CSS_SELECTOR, '.DsShellLeftPane__Item--Title').text
            topic_element.click()
            print(f"  Entered group: {topic_title}")
            
            time.sleep(2)  # Wait for animation
            self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '.DsShellLeftPaneDashboards__List')))
            
            # Process level-1 dashboards
            dashboard_links = self.driver.find_elements(By.CSS_SELECTOR, '.DsShellLeftPane__Item--Dashboard.level-1')
            print(f"  Found {len(dashboard_links)} dashboards")
            
            for idx, dash_link in enumerate(dashboard_links):
                try:
                    dashboard_id = self.extract_dashboard_id(dash_link)
                    title = dash_link.find_element(By.CSS_SELECTOR, '.DsShellLeftPane__Item--Title').text
                    
                    if dashboard_id in self.processed_ids:
                        print(f"    Skipping duplicate: {title}")
                        continue
                    
                    print(f"    Processing: {title} (ID: {dashboard_id})")
                    iframe_code = self.create_iframe(dash_link)
                    self.save_to_csv(dashboard_id, title, iframe_code)
                    self.processed_ids.add(dashboard_id)
                    
                except Exception as e:
                    print(f"    Error: {e}")
                    continue
            
            # Go back
            back_button = self.wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '.DsShellLeftPaneWrapper--Back')))
            back_button.click()
            time.sleep(1.5)
            
        except Exception as e:
            print(f"Topic error: {e}")
            try:
                back_btn = self.driver.find_element(By.CSS_SELECTOR, '.DsShellLeftPaneWrapper--Back')
                back_btn.click()
                time.sleep(1)
            except:
                pass
    
    def process_direct_dashboard(self, item, index):
        try:
            dash_link = item.find_element(By.CSS_SELECTOR, '.DsShellLeftPane__Item--Dashboard.level-0')
            dashboard_id = self.extract_dashboard_id(dash_link)
            title = dash_link.find_element(By.CSS_SELECTOR, '.DsShellLeftPane__Item--Title').text
            
            if dashboard_id in self.processed_ids:
                return
            
            print(f"[Item {index+1}] Direct dashboard: {title} (ID: {dashboard_id})")
            iframe_code = self.create_iframe(dash_link)
            self.save_to_csv(dashboard_id, title, iframe_code)
            self.processed_ids.add(dashboard_id)
            
        except Exception as e:
            print(f"Error processing direct dashboard: {e}")
    
    def extract_dashboard_id(self, element):
        href = element.get_attribute('href')
        if not href:
            href = element.find_element(By.XPATH, '..').get_attribute('href')
        
        match = re.search(r'dboard=(\d+)', href)
        if match:
            return match.group(1)
        raise ValueError(f"No ID in href: {href}")
    
    def create_iframe(self, dashboard_element):
        iframe_code = "ERROR"
        
        try:
            # Right click
            self.actions.context_click(dashboard_element).perform()
            time.sleep(0.5)
            
            # Click Share
            share = self.wait.until(EC.element_to_be_clickable((By.XPATH, "//*[contains(text(), 'Поделиться') or contains(@class, 'Поделиться')]")))
            share.click()
            
            # Wait modal
            self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '.ShareModalComponent')))
            time.sleep(1)
            
            # Configure dropdowns
            selects = self.driver.find_elements(By.CSS_SELECTOR, '.ShareModalComponent .AppSelect')
            options = ['demotest', 'Михайло Ломоносов', 'Все дэшборды']
            
            for i, select in enumerate(selects[:3]):
                if i < len(options):
                    self.select_dropdown(select, options[i])
            
            # Click switch and button
            switch = self.driver.find_element(By.CSS_SELECTOR, '.ShareModalComponent .SwitchBinary')
            switch.click()
            time.sleep(0.5)
            
            # Clear clipboard
            if PYPERCLIP_AVAILABLE:
                pyperclip.copy('')
            
            btn = self.driver.find_element(By.CSS_SELECTOR, '.ShareModalComponent .ActiveButton')
            btn.click()
            time.sleep(1)
            
            # Get iframe
            iframe_code = self.get_iframe_code()
            print(f"      Iframe captured: {iframe_code[:50]}...")
            
            # Close modal
            self.actions.send_keys(u'\ue00c').perform()
            time.sleep(0.5)
            
        except Exception as e:
            print(f"      Iframe error: {e}")
            try:
                self.actions.send_keys(u'\ue00c').perform()
            except:
                pass
        
        return iframe_code
    
    def select_dropdown(self, dropdown, text):
        try:
            dropdown.click()
            time.sleep(0.5)
            
            # Try exact match
            xpath = f"//div[contains(@class, 'DropListItem') and contains(., '{text}')]"
            item = self.wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
            item.click()
            time.sleep(0.3)
        except Exception as e:
            print(f"        Dropdown error for {text}: {e}")
    
    def get_iframe_code(self):
        # Try clipboard first
        if PYPERCLIP_AVAILABLE:
            try:
                time.sleep(0.5)  # Wait for copy
                clip = pyperclip.paste()
                if clip and '<iframe' in clip:
                    return clip
            except:
                pass
        
        # Try textareas
        textareas = self.driver.find_elements(By.CSS_SELECTOR, '.ShareModalComponent textarea, .ShareModalComponent input')
        for el in textareas:
            val = el.get_attribute('value')
            if val and '<iframe' in val:
                return val
        
        return "NOT_FOUND"
    
    def save_to_csv(self, did, title, code):
        try:
            with open(self.output_file, 'a', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([did, title, code.replace('\n', ' ') if code else ''])
        except Exception as e:
            print(f"CSV error: {e}")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('url')
    parser.add_argument('-o', '--output', default='iframes.csv')
    parser.add_argument('--headless', action='store_true')
    args = parser.parse_args()
    
    if not args.url.startswith(('http://', 'https://')):
        print("Error: URL must start with http:// or https://")
        sys.exit(1)
    
    extractor = DashboardIframeExtractor(args.url, args.output, args.headless)
    extractor.run()

if __name__ == '__main__':
    main()