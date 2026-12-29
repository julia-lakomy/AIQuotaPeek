# AIQuotaPeek — dokumentacja techniczna

## Przepływ danych

```mermaid
flowchart LR
    K[KWin: aktywne okno pełnoekranowe] -->|D-Bus| B[Usługa Python / Qt WebEngine]
    F[Falkon uruchamiany ręcznie] <-->|wspólny profil na dysku| B
    B -->|odczyt stron Usage| S[ChatGPT i Claude]
    B -->|127.0.0.1 + token| P[Widżet Plasma]
```

`backend/app.py` uruchamia usługę użytkownika `limity-ai-widget.service`. Tworzy jedną niewidoczną stronę Qt WebEngine i kolejno odczytuje strony Usage obu usług. Falkon jest potrzebny tylko do ręcznego logowania lub oglądania stron. Oba procesy używają dedykowanego profilu `limity-ai-widget`, ale nie powinny korzystać z niego jednocześnie: przed startem Falkona czytnik zamyka własną stronę i profil, a po zamknięciu Falkona tworzy je ponownie.

Usługa może uruchomić się przed sesją KDE i wówczas jej środowisko nie zawiera `DISPLAY` ani `WAYLAND_DISPLAY`. Przy otwieraniu Falkona pobiera bieżące zmienne sesji z menedżera `systemd --user`, a własne `QT_QPA_PLATFORM=offscreen` usuwa ze środowiska przeglądarki. Dzięki temu nie trzeba restartować usługi po zalogowaniu do KDE.

Adresy zapisane w czytniku to `https://chatgpt.com/settings/usage?tab=overview` oraz `https://claude.ai/new#settings/usage`.

Usługa pobiera `document.body.innerText`, przekazuje tekst do `backend/usage_parser.py` i przechowuje wynik w pamięci. Parser przelicza `x% used` na `100 − x%` pozostałego limitu, a `x% left` i `x% remaining` zachowuje jako procent pozostały. Zwraca procent i lokalny termin resetu limitu tygodniowego. Gdy Claude przekieruje na `/new` bez fragmentu `#settings/usage`, czytnik próbuje kliknąć przycisk „Usage” w niewidocznej stronie, po czym ponawia odczyt.

`plasmoid/contents/ui/main.qml` co 3 sekundy pobiera stan z lokalnego API. Panel pokazuje procent tygodniowy danej usługi. Rozwinięty widżet pokazuje limit tygodniowy, jego reset i godzinę ostatniego udanego odczytu. Brak limitu ma wartość `null`; widżet wyświetla wtedy „brak danych”.

`kwin/contents/code/main.js` raportuje przez D-Bus, czy aktywne okno jest pełnoekranowe. Sygnał jest też wysyłany co 30 sekund, więc usługa odzyskuje stan po restarcie. Jeśli przez ponad 90 sekund nie otrzyma raportu, wstrzymuje odczyt. Odczyt automatyczny jest wyłączony, gdy aktywne okno jest pełnoekranowe; po wyjściu z tego trybu następuje opóźnienie 15 sekund. To zapobiega wznowieniu odczytu po krótkim przełączeniu z gry na inne okno. Ręczny przycisk odświeżania w widżecie jest świadomym żądaniem użytkownika i może uruchomić odczyt mimo pauzy.

## Stan i lokalne API

API nasłuchuje tylko na `127.0.0.1`, domyślnie na porcie `41817`. Każde żądanie musi zawierać `X-Limity-Token` równy wartości w `~/.config/limity-ai-widget/config.json`. Instalator umieszcza tę samą wartość w pliku `Config.js` zainstalowanego widżetu. Nie dodawaj wartości tokenu do repozytorium ani do zgłoszeń błędów.

| Żądanie | Działanie |
| --- | --- |
| `GET /status` | Zwraca aktualny stan. |
| `POST /refresh` | Zleca odczyt stron; odpowiada `202`, zanim odczyt się zakończy. |
| `POST /open?service=all` | Otwiera obie strony w dedykowanym Falkonie. Parametr może też mieć wartość `chatgpt` lub `claude`. |
| `POST /finish` | Zleca zamknięcie okien dedykowanego Falkona przez KWin. |

Każda usługa w `GET /status` ma pole `weekly` z `remaining` (`0–100` lub `null`) i `reset` (tekst albo `null`), a także `state` i `lastRead`. Pole `session` pozostaje puste dla zgodności ze starszym widżetem. Stan `checking` oznacza oczekiwanie na pierwszy wynik; `ready` oznacza, że rozpoznano procent tygodniowy; `login` oznacza potrzebę logowania; `unavailable` oznacza nieudany odczyt.

Na poziomie całej usługi `paused` sygnalizuje pełny ekran lub brak aktualnego raportu KWin, `fullscreenKnown` mówi, czy raport dotarł, `browserOpen` oznacza, że dedykowany Falkon wciąż pracuje, a `busy` oznacza trwający odczyt. Po udanym odczycie `lastRead` zawiera lokalny czas z przesunięciem strefy. Podczas pauzy ostatnie wartości pozostają widoczne. Nieudany odczyt lub wygaśnięcie logowania może wyczyścić wartości danej usługi.

## Pliki i trwałość danych

| Ścieżka | Rola |
| --- | --- |
| `backend/app.py` | Niewidoczny czytnik, sterowanie Falkonem, lokalne API, obsługa D-Bus. |
| `backend/usage_parser.py` | Rozpoznawanie procentów i terminów resetu. |
| `plasmoid/contents/ui/main.qml` | Panel i szczegóły widżetu. |
| `kwin/contents/code/main.js` | Wykrywanie aktywnego okna pełnoekranowego. |
| `scripts/install.sh`, `scripts/uninstall.sh` | Instalacja i usuwanie pakietów oraz usługi. |
| `scripts/check_live.py` | Test bieżącego stanu bez wypisywania tokenu. |
| `tests/test_usage_parser.py` | Przykłady tekstu stron i oczekiwane wyniki parsera. |
| `~/.config/limity-ai-widget/config.json` | Port, lokalny token i ścieżka danych; uprawnienia `0600`. |
| `~/.local/share/limity-ai-widget/browser-config/falkon/profiles/limity-ai-widget` | Dedykowany profil i sesje logowania. |
| `~/.local/share/plasma/plasmoids/org.limityai.widget/contents/code/Config.js` | Port i lokalny token dla widżetu; uprawnienia `0600`. |

Katalog `.deps` zawiera opcjonalne moduły PyQt6 rozpakowane przez instalator i jest ignorowany przez Git. Usługa systemd wskazuje bezpośrednio na `backend/app.py` w katalogu projektu. Po przeniesieniu projektu instalator trzeba uruchomić ponownie. Obecne skrypty diagnostyczne i domyślna ścieżka konfiguracji czytnika zakładają standardowe lokalizacje `~/.config` i `~/.local/share`.

Nazwa projektu i przyszłego repozytorium to **AIQuotaPeek**, a nazwa widżetu widoczna w KDE to **Limity AI**. Identyfikator pakietu `org.limityai.widget`, nazwa usługi `limity-ai-widget.service` i ścieżki profilu zachowały dawne wartości, aby aktualizacja nie usunęła widżetu z panelu ani zapisanych sesji. Zmiana tych identyfikatorów wymagałaby osobnej migracji.

## Zmiany w parserze i sprawdzanie

Parser szuka nagłówka limitu tygodniowego oraz procentu w ograniczonym fragmencie tekstu po nagłówku. Nagłówek sesji może wyznaczać koniec tego fragmentu, ale jej limit nie jest odczytywany. Claude może też podawać tygodniowy limit jako „x% of your weekly limit used” pomiędzy nagłówkami „Your usage” i „This week”; termin resetu znajduje się poniżej. Gdy zamiast tego zdania pojawia się ostrzeżenie o tempie zużycia, parser bierze nieopisany procent zużycia z bloku „This week”, ale tylko jeśli blok zawiera termin resetu i dokładnie jeden taki procent. Nieudane rozpoznanie limitu trafia do dziennika usługi bez treści strony. Nową wersję strony najlepiej odwzorować krótkim przykładem w `tests/test_usage_parser.py`, aby przypadkowy procent z innej części strony nie stał się limitem.

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile backend/app.py backend/usage_parser.py
python3 scripts/check_live.py
```

`python3 scripts/check_live.py --refresh` dodatkowo zleca odczyt stron i czeka na wynik. Odmawia pracy, gdy pełny ekran jest aktywny lub Falkon jest otwarty. Wynik `GREEN` wymaga tygodniowych wartości ChatGPT i Claude.

Po zmianie Pythona zrestartuj `limity-ai-widget.service`. Po zmianie QML ponownie uruchom `bash scripts/install.sh`; działający panel Plasma może wymagać restartu `plasma-plasmashell.service`, aby wczytać nowy plik.
