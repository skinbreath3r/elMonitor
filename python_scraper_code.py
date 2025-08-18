# elgrad_monitor.py
import json
import os
import smtplib
import time
from datetime import datetime
from email.mime.text import MIMEText
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, NoSuchElementException

class ElgradMonitor:
    def __init__(self):
        self.email_from = os.getenv('EMAIL_FROM')
        self.email_password = os.getenv('EMAIL_PASSWORD') 
        self.email_to = os.getenv('EMAIL_TO')
        
        # Učitaj narudžbe iz environment varijable
        orders_json = os.getenv('ORDERS_JSON', '[]')
        self.orders = json.loads(orders_json)
        
        # Učitaj prethodne statuse
        self.load_previous_statuses()
        
    def load_previous_statuses(self):
        """Učitaj prethodne statuse iz datoteke"""
        try:
            with open('statuses.json', 'r') as f:
                self.previous_statuses = json.load(f)
        except FileNotFoundError:
            self.previous_statuses = {}
            
    def save_statuses(self):
        """Spremi trenutne statuse"""
        with open('statuses.json', 'w') as f:
            json.dump(self.previous_statuses, f)
            
    def create_driver(self):
        """Kreiraj Chrome driver za scraping"""
        options = Options()
        options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument('--window-size=1920,1080')
        options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36')
        
        return webdriver.Chrome(options=options)
        
    def scrape_order_status(self, order_id):
        """Dohvati status narudžbe"""
        driver = self.create_driver()
        
        try:
            url = f"https://pw2.elgrad.hr/skladiste/izdavanje/{order_id}"
            print(f"Scraping: {url}")
            
            driver.get(url)
            
            # Čekaj da se stranica učita
            time.sleep(8)
            
            # Pokušaj pronaći status kroz različite selektore
            status_selectors = [
                "//div[contains(@class, 'status')]",
                "//span[contains(@class, 'status')]", 
                "//td[contains(@class, 'status')]",
                "//span[contains(@class, 'badge')]",
                "//div[contains(@class, 'alert')]",
                "//span[contains(text(), 'Isporučeno')]",
                "//span[contains(text(), 'U obradi')]",
                "//span[contains(text(), 'Pripremanje')]",
                "//div[contains(text(), 'Isporučeno')]",
                "//div[contains(text(), 'U obradi')]",
                "//div[contains(text(), 'Pripremanje')]"
            ]
            
            for selector in status_selectors:
                try:
                    element = driver.find_element(By.XPATH, selector)
                    status = element.text.strip()
                    if status and len(status) < 50:
                        print(f"Pronađen status za {order_id}: {status}")
                        return status
                except NoSuchElementException:
                    continue
                    
            # Ako nema specifičnih elemenata, pokušaj s cijelom stranicom
            body_text = driver.find_element(By.TAG_NAME, "body").text
            
            # Traži ključne riječi u tekstu
            status_keywords = ['Isporučeno', 'U obradi', 'Pripremanje', 'Poslano', 'Gotovo']
            for keyword in status_keywords:
                if keyword in body_text:
                    print(f"Pronađen status (keyword) za {order_id}: {keyword}")
                    return keyword
                    
            print(f"Status nije pronađen za {order_id}")
            return None
            
        except Exception as e:
            print(f"Greška kod {order_id}: {str(e)}")
            return None
            
        finally:
            driver.quit()
            
    def send_email(self, order_id, old_status, new_status):
        """Pošalji email obavještenje"""
        if not self.email_from or not self.email_password:
            print("Email kredencijali nisu postavljeni")
            return
            
        subject = f"Elgrad - Promjena statusa narudžbe {order_id}"
        
        body = f"""
Poštovani,

Status vaše narudžbe {order_id} se promijenio:

🔄 Prethodni status: {old_status or 'Nepoznat'}
✅ Novi status: {new_status}
📅 Vrijeme: {datetime.now().strftime('%d.m.Y %H:%M')}

Možete provjeriti detalje na:
https://pw2.elgrad.hr/skladiste/izdavanje/{order_id}

Srdačan pozdrav!
Elgrad Monitor
        """
        
        try:
            msg = MIMEText(body, 'plain', 'utf-8')
            msg['Subject'] = subject
            msg['From'] = self.email_from
            msg['To'] = self.email_to
            
            # Gmail SMTP
            server = smtplib.SMTP('smtp.gmail.com', 587)
            server.starttls()
            server.login(self.email_from, self.email_password)
            server.send_message(msg)
            server.quit()
            
            print(f"Email poslan za {order_id}")
            
        except Exception as e:
            print(f"Greška kod slanja email-a: {str(e)}")
            
    def monitor_orders(self):
        """Glavna funkcija za praćenje narudžbi"""
        print(f"Pokretanje provjere u {datetime.now()}")
        print(f"Praćim {len(self.orders)} narudžbi")
        
        changes_detected = False
        
        for order in self.orders:
            order_id = order['id']
            print(f"\nProvjeravam narudžbu: {order_id}")
            
            # Dohvati trenutni status
            current_status = self.scrape_order_status(order_id)
            
            if current_status:
                # Provjeri da li se status promijenio
                previous_status = self.previous_statuses.get(order_id)
                
                if previous_status != current_status:
                    print(f"PROMJENA DETECTIRANA za {order_id}: {previous_status} -> {current_status}")
                    
                    # Pošalji email
                    self.send_email(order_id, previous_status, current_status)
                    
                    # Ažuriraj status
                    self.previous_statuses[order_id] = current_status
                    changes_detected = True
                else:
                    print(f"Status nepromijenjen za {order_id}: {current_status}")
            else:
                print(f"Nije moguće dohvatiti status za {order_id}")
                
            # Pauza između narudžbi
            time.sleep(3)
            
        # Spremi statuse ako su se promijenili
        if changes_detected:
            self.save_statuses()
            
        print(f"\nProvjera završena u {datetime.now()}")

if __name__ == "__main__":
    monitor = ElgradMonitor()
    monitor.monitor_orders()