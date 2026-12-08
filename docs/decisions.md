# Decyzje odbiegające od specyfikacji

Krótkie notatki według sekcji 11 specyfikacji.

- **2026-12-08 — pywaze API.** Spec zakłada nieznane sygnatury. Rzeczywiste API (1.2.6): `WazeRouteCalculator(region="EU").calc_routes(start, end)`, `duration` w minutach, `distance` w km. Biblioteka używa `curl_cffi` zamiast `httpx`, co trzeba sprawdzić na aarch64 (HA OS) przed M6.
- **2026-12-08 — Śledzenie pracy.** Etapy i zadania jako lokalny markdown w `.scratch/korki-gliwice/` (konfiguracja mattpocock/skills).
- **2026-12-08 — Prywatny `config.yaml`.** Współrzędne domu to dane prywatne, więc `config.yaml` jest w `.gitignore`, a w repo jest tylko `example-config.yaml` (zgodnie ze strukturą z sekcji 10).
- **2026-12-08 — Projekt Pythona przez `uv`.** `pyproject.toml` + `uv.lock`, Python 3.12 przypięty w `.python-version`.
- **2026-12-08 — Kamery identyfikowane przez `its_cam_id`, nie `snapshot_url`.** API ITS zwraca klatki pod dynamicznym `snapshotId`, więc w configu zamiast stałego `snapshot_url` jest `its_cam_id`, a URL wylicza resolver.
- **2026-12-08 — Trasa A→B a warianty Waze.** Waze zwraca różne warianty trasy jako „najlepszy” (zmieniają się między odczytami). Metryka trasy = najszybszy wariant w danej chwili; odcinki mierzone osobno, niezależnie od wariantu.
- **2026-12-08 — Resolver klatek ITS.** `POST /api/Map/GetMapObjects` z `{"kinds":[11]}` zwraca `lastValidSnapshotId` wszystkich kamer; odpytywanie częściej niż odświeżanie kamery (~10 min wieczorem) nic nie daje, więc collector pobierze klatkę tylko wtedy, gdy `lastValidSnapshotId` się zmieni.
- **2026-12-08 — Częstotliwość klatek.** Kamery ITS odświeżają się co 5 min. Collector odpytuje `GetMapObjects` (jedno lekkie żądanie dla wszystkich kamer) i pobiera klatkę tylko po zmianie `lastValidSnapshotId`; `snapshot_interval_s.intense` w configu oznacza częstotliwość sprawdzania, nie pobierania. Czas przejazdu z Waze (co 120 s) pozostaje głównym, szybkim sygnałem.
- **2026-12-08 — `snapshot.its_snapshot_id`.** Dodatkowa kolumna (poza schematem z 5.8): pozwala po restarcie wiedzieć, czy klatka jest nowa.
- **2026-12-08 — Harmonogram.** Zamiast osobnych zadań APScheduler jest jeden takt co 10 s i `Planner` decydujący, co jest zaległe (testowalne na sztucznym zegarze, jedno pobieranie naraz). Doszło `schedule.night` (22:00–5:00: nic nie pobieramy) i `snapshot_interval_s.normal: null` (ITS poza oknem 6–9 wyłączone, jak w mailu do ZDM). W weekend kolektor nic nie pobiera (norma liczona z dni roboczych).
- **2026-12-08 — Wykrywanie zmiany kadru: SSIM map krawędzi**, nie surowych obrazów. Surowe SSIM za mocno reaguje na zmianę oświetlenia (dzień/noc), a za słabo na obrót kamery.
- **2026-12-08 — Walidacja configu przez pydantic** (i tak potrzebny dla FastAPI w M3). Literówka w kluczu = błąd startu, nie cicha wartość domyślna.
- **2026-12-08 — Obraz bazowy dodatku: Debian zamiast Alpine.** Obrazy `base-python` HA są tylko na Alpine (musl) i od Pythona 3.13; `opencv-python-headless` nie ma kół dla musl/aarch64, a spec zabrania kompilacji ze źródeł. Używamy `ghcr.io/home-assistant/base-debian:trixie-2026.11.1` + `uv`, który instaluje Pythona 3.12 i zależności z `uv.lock`.
- **2026-12-08 — Kod w obrazie z tagu GitHuba.** Kontekst budowania dodatku to tylko katalog `korki_gliwice/`, więc Dockerfile pobiera archiwum `v<version>` z GitHuba. Każde wydanie = podbicie wersji w `korki_gliwice/config.yaml` i `pyproject.toml` (test pilnuje zgodności) + tag `v<version>`.
- **2026-12-08 — Konfiguracja dodatku w `/config/config.yaml` (mapowanie `addon_config`)**, nie w `/data/config.yaml` ze spec: plik jest wtedy widoczny i edytowalny w Studio Code Server. `/data` zostaje na SQLite i obrazy referencyjne, `/tmp` (tmpfs) na surowe klatki.
- **2026-12-08 — Bez `watchdog` w wersji 0.2.** Kolektor nie ma jeszcze serwera HTTP (`/healthz` przyjdzie z FastAPI w M3).
- **2026-12-08 — `example-config.yaml` zamiast `config.example.yaml`.** Supervisor HA traktuje każdy plik `**/config.*` w repozytorium jako konfigurację dodatku; `config.example.yaml` w katalogu głównym był błędnie wczytywany jako dodatek.
- **2026-12-08 — Błąd w `.gitignore` (naprawiony w 0.2.2).** Reguła `config.yaml` ignorowała też `korki_gliwice/config.yaml`, więc Supervisor nie widział dodatku. Teraz `/config.yaml` (tylko katalog główny); test pilnuje, że `korki_gliwice/config.yaml` jest w repo.
