"""
Automatizovaný webový scraper pro ePoptávka.cz a AAAPoptávka.cz
Využívá Playwright pro přihlášení, odkliknutí kontaktu a vyčtení telefonu/e-mailu.
"""
import re
import os
import json
from pathlib import Path
from typing import Dict, Any, Optional
from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page
from config import Config

BASE_DIR = Path(__file__).resolve().parent
COOKIES_DIR = BASE_DIR / ".sessions"
COOKIES_DIR.mkdir(exist_ok=True)

EPOPTAVKA_STATE = COOKIES_DIR / "epoptavka_state.json"
AAAPOPTAVKA_STATE = COOKIES_DIR / "aaapoptavka_state.json"


HELPDESK_PHONES = ["251510908", "222551815", "251 510 908", "222 551 815"]
HELPDESK_EMAILS = ["info@epoptavka.cz", "info@aaapoptavka.cz", "podpora@epoptavka.cz"]


def _extract_phone_from_text(text: str) -> Optional[str]:
    """Vyhledá české / slovenské telefonní číslo v textu, ignoruje infolinky portálů."""
    matches = re.findall(r"(\+?(?:420|421)[\s\-–]?[1-9][0-9]{2}[\s\-–]?[0-9]{3}[\s\-–]?[0-9]{3}|[1-9][0-9]{2}[\s\-–]?[0-9]{3}[\s\-–]?[0-9]{3})", text)
    for m in matches:
        clean = "".join(c for c in m if c.isdigit())
        if not any(h.replace(" ", "") in clean for h in HELPDESK_PHONES):
            return m.strip()
    return None


def _extract_email_from_text(text: str) -> Optional[str]:
    """Vyhledá e-mailovou adresu v textu (s výjimkou domén portálů a infolinek)."""
    emails = re.findall(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text)
    for em in emails:
        clean = em.lower()
        if not any(h in clean for h in HELPDESK_EMAILS) and "epoptavka" not in clean and "aaapoptavka" not in clean and "wattino" not in clean:
            return em.strip()
    return None


class PortalScraper:
    def __init__(self):
        self.headless = Config.HEADLESS_BROWSER

    # ==========================================================
    # 1. ePoptávka.cz
    # ==========================================================
    def login_epoptavka(self, page: Page) -> bool:
        """Přihlásí se do ePoptávka.cz pokud uživatel není přihlášen."""
        user = Config.EPOPTAVKA_USER
        password = Config.EPOPTAVKA_PASSWORD

        if not user or not password:
            print("[EPOPTAVKA] Chybí uživatelské jméno nebo heslo v konfiguraci.")
            return False

        print("[EPOPTAVKA] Přihlašuji se do systému...")
        try:
            page.goto("https://www.epoptavka.cz/prihlaseni", timeout=25000, wait_until="domcontentloaded")
            page.wait_for_timeout(1000)

            # Odmítnutí / potvrzení cookie lišty, pokud překáží
            cookie_btn = page.locator('button:has-text("Povolit vše"), button:has-text("Rozumím")').first
            if cookie_btn.is_visible(timeout=2000):
                cookie_btn.click()
                page.wait_for_timeout(500)

            email_input = page.locator('input[name="login"], input[name="email"], input#login').first
            pass_input = page.locator('input[name="password"], input#password').first

            if email_input.is_visible(timeout=4000) and pass_input.is_visible(timeout=4000):
                email_input.fill(user)
                pass_input.fill(password)
                
                submit_btn = page.locator('button:has-text("Přihlásit"), input[type="submit"]').first
                submit_btn.click()
                page.wait_for_timeout(3500)
                print(f"[EPOPTAVKA] Přihlášení dokončeno, aktuální URL: {page.url}")
                return True
            else:
                print("[EPOPTAVKA] Přihlašovací pole nenalezeno, zřejmě již přihlášen.")
                return True
        except Exception as e:
            print(f"[EPOPTAVKA] Chyba při přihlašování: {e}")
            return False

    def scrape_epoptavka_detail(self, detail_url: str) -> Dict[str, Any]:
        """
        Otevře detail zakázky na ePoptávka.cz, odklikne zobrazení kontaktu
        a stáhne jméno, telefon a e-mail.
        """
        result = {
            "client_name": "",
            "client_phone": "",
            "client_email": "",
            "full_description": "",
            "location": "",
            "success": False
        }

        with sync_playwright() as p:
            browser: Browser = p.chromium.launch(
                headless=self.headless,
                args=["--no-sandbox", "--disable-setuid-sandbox"]
            )
            
            # Obnova existujícího session/cookies pokud existuje
            context_kwargs = {}
            if EPOPTAVKA_STATE.exists():
                context_kwargs["storage_state"] = str(EPOPTAVKA_STATE)
                
            context: BrowserContext = browser.new_context(**context_kwargs)
            page: Page = context.new_page()

            try:
                print(f"[EPOPTAVKA] Otevírám zakázku: {detail_url}")
                page.goto(detail_url, timeout=30000, wait_until="domcontentloaded")
                page.wait_for_timeout(2000)

                # Kontrola, zda nejsme na přihlašovací stránce
                if "prihlaseni" in page.url.lower() or page.locator('input[type="password"]').is_visible(timeout=2000):
                    self.login_epoptavka(page)
                    # Po přihlášení znovu otevřeme detail zakázky
                    page.goto(detail_url, timeout=30000, wait_until="domcontentloaded")
                    page.wait_for_timeout(2000)

                # Hledání tlačítka pro odkrytí kontaktu
                reveal_btn = page.locator(
                    'button:has-text("Zobrazit kontakt"), a:has-text("Zobrazit kontakt"), '
                    'button:has-text("Odkrýt kontakt"), a:has-text("Odkrýt kontakt"), '
                    '.btn-reveal-contact, #reveal-contact'
                ).first
                
                if reveal_btn.is_visible(timeout=3000):
                    print("[EPOPTAVKA] Nalezeno tlačítko pro odkrytí kontaktu – klikám.")
                    reveal_btn.click()
                    page.wait_for_timeout(2000)

                # Získání celého textu stránky pro extrakci
                page_text = page.locator("body").inner_text()
                result["full_description"] = page_text

                # 1. Hledání telefonu
                tel_link = page.locator('a[href^="tel:"]').first
                if tel_link.is_visible(timeout=1000):
                    result["client_phone"] = tel_link.inner_text().strip()
                else:
                    result["client_phone"] = _extract_phone_from_text(page_text) or ""

                # 2. Hledání e-mailu
                mail_link = page.locator('a[href^="mailto:"]').first
                if mail_link.is_visible(timeout=1000):
                    href = mail_link.get_attribute("href") or ""
                    clean_mail = href.replace("mailto:", "").split("?")[0].strip()
                    if "epoptavka" not in clean_mail.lower():
                        result["client_email"] = clean_mail
                
                if not result["client_email"]:
                    result["client_email"] = _extract_email_from_text(page_text) or ""

                # 3. Hledání jména klienta
                name_elem = page.locator('.contact-person, .author-name, .contact-name, strong:has-text("Jméno:"), strong:has-text("Zadavatel:")').first
                if name_elem.is_visible(timeout=1000):
                    text = name_elem.inner_text().strip()
                    text = re.sub(r'^(Jméno|Zadavatel|Kontaktní osoba):\s*', '', text, flags=re.IGNORECASE)
                    result["client_name"] = text
                else:
                    # Pokus o regex z textu
                    name_match = re.search(r"(?:Jméno|Zadavatel|Kontaktní osoba):\s*([A-ZÁ-Ž][a-zá-ž]+ [A-ZÁ-Ž][a-zá-ž]+)", page_text)
                    if name_match:
                        result["client_name"] = name_match.group(1).strip()

                # Uložení session stavu pro příště
                context.storage_state(path=str(EPOPTAVKA_STATE))

                # Považujeme za úspěch, pokud máme alespoň e-mail nebo telefon
                if result["client_email"] or result["client_phone"]:
                    result["success"] = True
                    print(f"[EPOPTAVKA] Úspěšně získáno: Jméno={result['client_name']}, Tel={result['client_phone']}, E-mail={result['client_email']}")
                else:
                    debug_shot = COOKIES_DIR / f"debug_epoptavka_{int(os.times().elapsed * 1000)}.png"
                    try:
                        page.screenshot(path=str(debug_shot), full_page=True)
                        print(f"[EPOPTAVKA] Nepodařilo se vyčíst kontakt z {detail_url} (screenshot: {debug_shot})")
                    except Exception:
                        print(f"[EPOPTAVKA] Nepodařilo se vyčíst telefon ani e-mail z {detail_url}")

            except Exception as e:
                debug_shot = COOKIES_DIR / f"debug_epoptavka_err_{int(os.times().elapsed * 1000)}.png"
                try:
                    page.screenshot(path=str(debug_shot), full_page=True)
                except Exception:
                    pass
                print(f"[EPOPTAVKA] Chyba při scrapování: {e}")
            finally:
                browser.close()

        return result

    # ==========================================================
    # 2. AAAPoptávka.cz
    # ==========================================================
    def login_aaapoptavka(self, page: Page) -> bool:
        """Přihlásí se do AAAPoptávka.cz."""
        user = Config.AAAPOPTAVKA_USER
        password = Config.AAAPOPTAVKA_PASSWORD

        if not user or not password:
            print("[AAAPOPTAVKA] Chybí uživatelské jméno nebo heslo v konfiguraci.")
            return False

        print("[AAAPOPTAVKA] Přihlašuji se do systému...")
        try:
            page.goto("https://www.aaapoptavka.cz/prihlaseni", timeout=25000, wait_until="domcontentloaded")
            page.wait_for_timeout(1000)

            email_input = page.locator('input[name="email"], input[type="email"], input#email').first
            pass_input = page.locator('input[name="password"], input#password').first

            if email_input.is_visible(timeout=4000) and pass_input.is_visible(timeout=4000):
                email_input.fill(user)
                pass_input.fill(password)
                
                submit_btn = page.locator('button:has-text("Přihlásit"), input[type="submit"]').first
                submit_btn.click()
                page.wait_for_timeout(3500)
                print(f"[AAAPOPTAVKA] Přihlášení dokončeno, aktuální URL: {page.url}")
                return True
            else:
                print("[AAAPOPTAVKA] Formulář nenalezen, zřejmě již přihlášen.")
                return True
        except Exception as e:
            print(f"[AAAPOPTAVKA] Chyba při přihlašování: {e}")
            return False

    def scrape_aaapoptavka_detail(self, detail_url: str) -> Dict[str, Any]:
        """Otevře detail zakázky na AAAPoptávka.cz a získá kontakt."""
        result = {
            "client_name": "",
            "client_phone": "",
            "client_email": "",
            "full_description": "",
            "location": "",
            "success": False
        }

        with sync_playwright() as p:
            browser: Browser = p.chromium.launch(
                headless=self.headless,
                args=["--no-sandbox", "--disable-setuid-sandbox"]
            )
            
            context_kwargs = {}
            if AAAPOPTAVKA_STATE.exists():
                context_kwargs["storage_state"] = str(AAAPOPTAVKA_STATE)

            context: BrowserContext = browser.new_context(**context_kwargs)
            page: Page = context.new_page()

            try:
                # Vždy se ujistíme, že jsme přihlášeni
                if not AAAPOPTAVKA_STATE.exists():
                    self.login_aaapoptavka(page)
                    context.storage_state(path=str(AAAPOPTAVKA_STATE))

                print(f"[AAAPOPTAVKA] Otevírám zakázku: {detail_url}")
                page.goto(detail_url, timeout=30000, wait_until="domcontentloaded")
                page.wait_for_timeout(2000)

                # Kontrola přihlášení
                if page.locator('a[href*="prihlaseni"]').is_visible(timeout=1500) or "prihlaseni" in page.url.lower():
                    self.login_aaapoptavka(page)
                    context.storage_state(path=str(AAAPOPTAVKA_STATE))
                    page.goto(detail_url, timeout=30000, wait_until="domcontentloaded")
                    page.wait_for_timeout(2000)

                # Kliknutí na zobrazení kontaktu pokud je přítomno
                reveal_btn = page.locator(
                    'button:has-text("Kontakt na zákazníka"), a:has-text("Kontakt na zákazníka"), '
                    'button:has-text("Zobrazit kontakt"), a:has-text("Zobrazit kontakt")'
                ).first
                
                if reveal_btn.is_visible(timeout=2500):
                    reveal_btn.click()
                    page.wait_for_timeout(1500)

                page_text = page.locator("body").inner_text()
                result["full_description"] = page_text

                # Hledání e-mailu klienta (vyřazujeme infolinky)
                result["client_email"] = _extract_email_from_text(page_text) or ""

                # Hledání telefonu klienta (vyřazujeme infolinky)
                result["client_phone"] = _extract_phone_from_text(page_text) or ""

                # Jméno
                name_elem = page.locator('.author, .contact-person, strong:has-text("Jméno:")').first
                if name_elem.is_visible(timeout=1000):
                    text = name_elem.inner_text().strip()
                    result["client_name"] = re.sub(r'^(Jméno|Zadavatel):\s*', '', text, flags=re.IGNORECASE)

                context.storage_state(path=str(AAAPOPTAVKA_STATE))

                if result["client_email"] or result["client_phone"]:
                    result["success"] = True
                    print(f"[AAAPOPTAVKA] Úspěšně získáno: Jméno={result['client_name']}, Tel={result['client_phone']}, E-mail={result['client_email']}")

            except Exception as e:
                print(f"[AAAPOPTAVKA] Chyba při scrapování: {e}")
            finally:
                browser.close()

        return result
