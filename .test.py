"""
Skrypt do automatycznego testowania routów Flask
Testuje wszystkie endpointy z routes.py
"""

import requests
from urllib.parse import urljoin
from colorama import init, Fore, Style
import time

# Inicjalizacja colorama
init(autoreset=True)

# Konfiguracja
BASE_URL = "localhost:5000"  # Zmień jeśli Twoja aplikacja działa na innym porcie
SESSION = requests.Session()

# Dane testowe
TEST_USER = {
    "username": "test_user_autotest",
    "password": "TestPassword123!"
}

TEST_USER_2 = {
    "username": "test_user_2_autotest",
    "password": "TestPassword456!"
}

class RoutesTester:
    def __init__(self, base_url):
        self.base_url = base_url
        self.session = requests.Session()
        self.results = {
            "passed": [],
            "failed": [],
            "skipped": []
        }

    def print_header(self, text):
        print(f"\n{'='*60}")
        print(f"{Fore.CYAN}{Style.BRIGHT}{text}")
        print(f"{'='*60}\n")

    def print_test(self, method, route, status, expected=None, message=""):
        if status == "PASS":
            color = Fore.GREEN
            self.results["passed"].append(f"{method} {route}")
        elif status == "FAIL":
            color = Fore.RED
            self.results["failed"].append(f"{method} {route}")
        else:
            color = Fore.YELLOW
            self.results["skipped"].append(f"{method} {route}")

        status_text = f"[{status}]"
        expected_text = f" (expected: {expected})" if expected else ""
        print(f"{color}{status_text:<8} {method:<6} {route:<40}{expected_text} {message}")

    def test_get(self, route, expected_status=200, auth_required=False, description=""):
        """Testuje route GET"""
        try:
            url = urljoin(self.base_url, route)
            response = self.session.get(url, allow_redirects=False)

            if auth_required and response.status_code == 302:
                # Redirect do logowania jest OK dla chronionych routów
                self.print_test("GET", route, "PASS", expected_status,
                              f"→ {response.status_code} (redirect to login)")
                return True

            if response.status_code == expected_status:
                self.print_test("GET", route, "PASS", expected_status,
                              f"→ {response.status_code}")
                return True
            else:
                self.print_test("GET", route, "FAIL", expected_status,
                              f"→ {response.status_code}")
                return False
        except Exception as e:
            self.print_test("GET", route, "FAIL", expected_status, f"Exception: {str(e)}")
            return False

    def test_post(self, route, data=None, expected_status=200, description=""):
        """Testuje route POST"""
        try:
            url = urljoin(self.base_url, route)
            response = self.session.post(url, data=data, allow_redirects=False)

            if response.status_code == expected_status or response.status_code == 302:
                self.print_test("POST", route, "PASS", expected_status,
                              f"→ {response.status_code}")
                return True
            else:
                self.print_test("POST", route, "FAIL", expected_status,
                              f"→ {response.status_code}")
                return False
        except Exception as e:
            self.print_test("POST", route, "FAIL", expected_status, f"Exception: {str(e)}")
            return False

    def register_test_user(self, user_data):
        """Rejestruje użytkownika testowego"""
        data = {
            "username": user_data["username"],
            "password": user_data["password"],
            "password2": user_data["password"]
        }
        return self.test_post("/register", data=data, expected_status=302)

    def login_test_user(self, user_data):
        """Loguje użytkownika testowego"""
        data = {
            "username": user_data["username"],
            "password": user_data["password"]
        }
        return self.test_post("/login", data=data, expected_status=302)

    def create_test_post(self):
        """Tworzy testowy post"""
        data = {
            "content": "Test post content from automated testing"
        }
        return self.test_post("/post", data=data, expected_status=302)

    def run_all_tests(self):
        """Uruchamia wszystkie testy"""

        self.print_header("🚀 ROZPOCZYNAM TESTY ROUTÓW FLASK")

        # 1. Testy publicznych stron (bez logowania)
        self.print_header("1️⃣  PUBLICZNE STRONY (bez logowania)")
        self.test_get("/", 200)
        self.test_get("/login", 200)
        self.test_get("/register", 200)
        self.test_get("/about", 200)
        self.test_get("/mate/bro/rascal", 200)

        # 2. Testy stron chronionych (powinny przekierować do logowania)
        self.print_header("2️⃣  CHRONIONE STRONY (przed zalogowaniem)")
        self.test_get("/messages", 302, auth_required=True)
        self.test_get("/settings", 302, auth_required=True)
        self.test_get("/profile/test_user", 302, auth_required=True)

        # 3. Rejestracja testowego użytkownika
        self.print_header("3️⃣  REJESTRACJA TESTOWEGO UŻYTKOWNIKA")
        self.register_test_user(TEST_USER)

        # 4. Logowanie
        self.print_header("4️⃣  LOGOWANIE")
        self.login_test_user(TEST_USER)

        # 5. Testy zalogowanego użytkownika
        self.print_header("5️⃣  STRONY DLA ZALOGOWANYCH")
        self.test_get("/", 200)
        self.test_get("/messages", 200)
        self.test_get("/settings", 200)
        self.test_get(f"/profile/{TEST_USER['username']}", 200)
        self.test_get("/search?q=test", 200)

        # 6. Tworzenie posta
        self.print_header("6️⃣  TWORZENIE POSTA")
        self.create_test_post()

        # 7. Testowanie dynamicznych routów
        self.print_header("7️⃣  DYNAMICZNE ROUTY")
        self.test_get(f"/profile/{TEST_USER['username']}", 200)
        self.test_get("/post/1", 200)  # Zakładamy że post 1 istnieje
        self.test_get("/messages/1", 200)  # Chat z user_id=1
        self.test_get("/post/reactions/1", 200)  # Reakcje do posta 1

        # 8. Testowanie reakcji (POST)
        self.print_header("8️⃣  SYSTEM REAKCJI")
        self.test_post("/react/1/plus", expected_status=200)
        self.test_post("/react/1/minus", expected_status=200)

        # 9. Testowanie edycji profilu
        self.print_header("9️⃣  EDYCJA PROFILU")
        self.test_get("/settings/edit-profile", 200)
        profile_data = {
            "bio": "Test bio from automated testing",
            "banner_style": "cover"
        }
        self.test_post("/settings/edit-profile", data=profile_data, expected_status=302)

        # 10. Testowanie zmiany hasła
        self.print_header("🔟 ZMIANA HASŁA")
        password_data = {
            "old_password": TEST_USER["password"],
            "new_password": "NewTestPassword123!",
            "new_password2": "NewTestPassword123!"
        }
        self.test_post("/settings/change-password", data=password_data, expected_status=302)

        # 11. Test wyszukiwarki
        self.print_header("1️⃣1️⃣  WYSZUKIWARKA")
        self.test_get("/search?q=test", 200)
        self.test_get("/search?q=", 302)  # Pusty query powinien przekierować

        # 12. Test nieistniejących stron (404)
        self.print_header("1️⃣2️⃣  TESTY 404")
        self.test_get("/nonexistent-page", 404)
        self.test_get("/profile/nonexistentuser123456", 200)  # Profil wyświetli się jako nieistniejący

        # 13. Test wylogowania
        self.print_header("1️⃣3️⃣  WYLOGOWANIE")
        self.test_get("/logout", 302)

        # 14. Test uploadu plików
        self.print_header("1️⃣4️⃣  UPLOAD PLIKÓW")
        self.test_get("/uploads/test.jpg", 404)  # Testujemy czy route istnieje

        # 15. Podsumowanie
        self.print_summary()

    def print_summary(self):
        """Wyświetla podsumowanie testów"""
        self.print_header("📊 PODSUMOWANIE TESTÓW")

        total = len(self.results["passed"]) + len(self.results["failed"]) + len(self.results["skipped"])
        passed = len(self.results["passed"])
        failed = len(self.results["failed"])
        skipped = len(self.results["skipped"])

        print(f"{Fore.GREEN}✅ Zaliczone: {passed}/{total}")
        print(f"{Fore.RED}❌ Niezaliczone: {failed}/{total}")
        print(f"{Fore.YELLOW}⏭️  Pominięte: {skipped}/{total}")

        if failed > 0:
            print(f"\n{Fore.RED}Niezaliczone testy:")
            for test in self.results["failed"]:
                print(f"  - {test}")

        success_rate = (passed / total * 100) if total > 0 else 0
        print(f"\n{Fore.CYAN}Wskaźnik sukcesu: {success_rate:.1f}%")

        if success_rate == 100:
            print(f"\n{Fore.GREEN}{Style.BRIGHT}🎉 WSZYSTKIE TESTY ZALICZONE! 🎉")
        elif success_rate >= 80:
            print(f"\n{Fore.YELLOW}⚠️  Większość testów zaliczona, ale są pewne problemy")
        else:
            print(f"\n{Fore.RED}❌ Wiele testów nie powiodło się - wymaga uwagi!")


def main():
    print(f"{Fore.CYAN}{Style.BRIGHT}")
    print("╔════════════════════════════════════════════════════════════╗")
    print("║          🧪 FLASK ROUTES AUTOMATED TESTER 🧪              ║")
    print("║                                                            ║")
    print("║  Testowanie wszystkich routów z routes.py                 ║")
    print("╚════════════════════════════════════════════════════════════╝")
    print(Style.RESET_ALL)

    # Sprawdź czy aplikacja działa
    try:
        response = requests.get(BASE_URL, timeout=5)
        print(f"{Fore.GREEN}✅ Aplikacja Flask jest dostępna pod {BASE_URL}")
    except requests.exceptions.ConnectionError:
        print(f"{Fore.RED}❌ BŁĄD: Nie można połączyć się z aplikacją pod {BASE_URL}")
        print(f"{Fore.YELLOW}Upewnij się, że aplikacja Flask jest uruchomiona!")
        return

    time.sleep(1)

    # Uruchom testy
    tester = RoutesTester(BASE_URL)
    tester.run_all_tests()


if __name__ == "__main__":
    main()
