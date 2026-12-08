# Korki Gliwice — dodatek

Na razie (wersja 0.2) dodatek tylko **zbiera dane**: czasy przejazdu z Waze i stopklatki z kamer ITS Gliwice zapisuje do bazy SQLite w `/data/korki.db`. Interfejs i powiadomienia przyjdą w kolejnych wersjach.

## Konfiguracja

1. Uruchom dodatek raz. Zatrzyma się z komunikatem w logu i utworzy plik
   `/addon_configs/<id>_korki_gliwice/config.yaml` (wzór).
2. Otwórz ten plik w **Studio Code Server** (≡ → File → Open Folder… → `/addon_configs/`, folder `…_korki_gliwice`) i wklej swoją konfigurację (trasa, odcinki, kamery).
   Ścieżki `storage`, `retention.snapshots_dir` i `view_check.reference_dir` są ignorowane: dodatek używa `/data` i `/tmp`.
3. W zakładce **Konfiguracja** dodatku wpisz opcjonalnie e-mail kontaktowy (trafia do User-Agent zapytań do ITS).
4. Uruchom dodatek ponownie i sprawdź **Log**: powinny pojawiać się wpisy `travel_time` (oraz `snapshot` w dni robocze 6:00–9:00).

## Zasoby

- Surowe klatki trzymane są w `/tmp` (RAM), więc nie zużywają karty SD. Na kartę trafia tylko baza SQLite (tryb WAL, małe wiersze).
- W nocy (22:00–5:00) i w weekendy dodatek niczego nie pobiera.
