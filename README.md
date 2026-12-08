# Korek czy nie? — poranny monitor ruchu w Gliwicach

Prywatny projekt: rano pokazuje, czy na trasie dom → praca zaczyna się korek (czas przejazdu z Waze + stopklatki z kamer ITS Gliwice z liczeniem aut w strefach).

Status: M1 (kolektor danych) + dodatek Home Assistant z kolektorem.

## Uruchomienie (development)

```
uv sync
cp example-config.yaml config.yaml   # uzupełnij trasę, odcinki i kamery
uv run pytest
uv run python -m app.collector       # zbieranie danych do data/korki.db
uv run scripts/probe.py --snapshots  # jednorazowy podgląd źródeł
```

## Ograniczenia

- Waze: nieoficjalny endpoint (`pywaze`), tylko do użytku osobistego, niska częstotliwość zapytań.
- ITS Gliwice: robots.txt ogranicza automatyczny dostęp; wysłano prośbę o zgodę do ZDM. Do czasu odpowiedzi: jedna kamera, tylko dni robocze 6:00–9:00, klatka pobierana tylko po zmianie (~co 5 min), surowe obrazy nie są publikowane.

## Instalacja na Home Assistant OS (Raspberry Pi 4)

1. Ustawienia → Apps (dawniej Dodatki) → App Store → ⋮ → Repositories → dodaj `https://github.com/Virenek/Gliwickie-korki`. Nie przez Marketplace/HACS: on nie instaluje dodatków.
2. Zainstaluj „Korki Gliwice” (budowanie na Pi trwa kilka–kilkanaście minut).
3. Dalej według zakładki „Dokumentacja” dodatku (`korki_gliwice/DOCS.md`).

Dodatek buduje się z obrazu Debian (`base-debian`) + `uv`, bo OpenCV nie ma gotowych pakietów dla Alpine na aarch64.
