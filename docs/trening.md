# Uczenie na własnych danych

[Dokumentacja główna](../README.md) · [Opis matematyczny](metoda.md)

Wydanie zawiera funkcje dopasowujące obie wersje, parametry obliczeniowe gotowych modeli i przykłady fikcyjnych danych. Do własnego treningu służy osobny, sprawdzany format liczbowy. Kod nie otwiera akt i nie musi znać nazw osób, dat ani miejsc.

## Przebieg próbny

Z katalogu repozytorium po instalacji zależności wykonaj

```sh
python examples/generate.py
python tools/train.py examples/train.json --run pierwsza
python riversar.py examples/open.json --parameters runs/pierwsza/parametry.json
python riversar.py examples/open.json --version 2.1 --parameters runs/pierwsza/parametry21.json
python tools/evaluate.py examples/test.json --parameters runs/pierwsza --day 1
python tools/evaluate.py examples/test.json --parameters runs/pierwsza --known
```

[Generator](../examples/generate.py) używa stałych ziaren i tworzy 104 fikcyjne wiersze treningowe oraz 39 kontrolnych. Grupy i identyfikatory są rozłączne. Pliki są już w repozytorium. Pierwsze polecenie pozwala odtworzyć je od początku, zastępując obydwa przykłady. Nie używaj plików w `examples/` do przechowywania rzeczywistych danych.

Każde nowe uruchomienie wymaga odrębnej nazwy `--run`. Gotowe parametry z repozytorium pozostają bez zmian. Własne wyniki trafiają do `runs/`, pomijanego przez Git.

- Domyślne dopasowanie estymuje parametry rozkładów odległości i czasu. Nie oblicza przedziałów niepewności.
- `--full` uruchamia także sprawdzian z odkładaniem całych rzek, punkty odniesienia i 500 powtórzeń losowania rzek ze zwracaniem dla każdej wersji. Trwa dłużej. Wersja 2.1 korzysta z wielu procesów.
- Przy ocenie bez `--parameters` skrypt ładuje opublikowane parametry. Przy `--day 1` ocenia wiersze, dla których czas do odnalezienia przekracza jedną dobę. Przy `--known` używa czasu odnalezienia. Odległość obserwowana służy wyłącznie do punktacji.
- Pełną ścieżkę obliczeń można przećwiczyć poleceniami

```sh
python tools/train.py examples/train.json --run pelna --full
python tools/evaluate.py examples/test.json --parameters runs/pelna --day 1
```

Dane syntetyczne sprawdzają działanie programów. Wynik uzyskany na nich nie mierzy jakości prognoz dla rzeczywistych rzek.

## Format tabeli

Przygotuj dwa pliki JSON w UTF-8. Pole `rola` przyjmuje wartość `uczaca` w pliku treningowym i `kontrolna` w osobnym pliku oceny. Poniższy fragment pokazuje pojedynczy wiersz. Do dopasowania potrzebna jest większa próba.

```json
{
  "rola": "uczaca",
  "wiersze": [
    {
      "id": "S001",
      "rzeka": "R03",
      "waga": 1,
      "t_doby": 4.2,
      "tw_c": 9.5,
      "q_m3s": 175,
      "dx_km": 1.8,
      "przegrody": [[3.5, "jaz"], [20, "zapora"]]
    }
  ]
}
```

| Pole | Warunek |
| --- | --- |
| `id` | Unikatowy kod wiersza w pliku. Nadaj lokalny kod techniczny. |
| `rzeka` | Stały kod grupy. Wszystkie wiersze z jednej rzeki muszą mieć ten sam kod. |
| `waga` | Dodatnia. W archiwalnym badaniu jedno zdarzenie otrzymywało łączną wagę 1. |
| `t_doby` | Czas do odnalezienia, od zera. Przy dopasowaniu stosowane jest minimum 0,02 doby. |
| `tw_c` | Temperatura wody w °C. |
| `q_m3s` | Dodatni przepływ w m³/s. |
| `dx_km` | Obserwowana odległość w dół rzeki w kilometrach. W treningu dolny próg to 0,05 km. |
| `przegrody` | Pary odległość w kilometrach i rodzaj przegrody. Przy braku przegród podaj pustą listę. |

Kody mogą mieć do 32 znaków ASCII. Dozwolone są litery, cyfry, łącznik i podkreślenie. Program odrzuca obce pola oraz nieprawidłową rolę pliku. Samo oznaczenie roli nie wykrywa zduplikowanych zdarzeń w różnych plikach. Rozdziel zbiory przed rozpoczęciem strojenia.

**Wymagania pełnej walidacji.** Każda próba po odłożeniu rzeki musi pozwalać na estymację modelu czasu, w tym mieć zróżnicowaną temperaturę. Dla każdego badanego progu od 0,25 do 60 dób potrzebne są obserwacje trwające dłużej na co najmniej dwóch rzekach. Mała lub jednorodna próba może prowadzić do osobliwości w regresji, także przy losowaniu bootstrapowym.

## Związek z badaniem historycznym

W wersji 2.0 optymalizacja dotyczy gęstości logarytmu odległości, a przegrody stosuje się przy prognozie. W 2.1 optymalizowane jest prawdopodobieństwo przedziału od $x/1{,}2$ do $1{,}2x$ z uwzględnieniem ograniczenia prędkości i przegród. Obie wersje zachowują pierwotne funkcje celu, zakresy parametrów i punkty startowe.

W historycznym przygotowaniu cech przepływ średni rzeki mnożono przez ograniczoną do zakresu 0,2–6 anomalię przepływu. Przy braku anomalii przyjmowano 1. Z danych osi rzek wyłączano przegrody do 80 m od początku badanego odcinka oraz przy końcu osi w ostatnich 500 m. Publiczny interfejs przyjmuje już przygotowane wartości. Nie pobiera reanaliz ani geometrii.

Zmieniono wczytywanie danych i zapis własnych przebiegów. Testy oddzielono od infrastruktury serwisu. Skrypt `tools/evaluate.py` służy do punktacji własnej próby w Pythonie. Historyczny test przeprowadzał oddzielnie silniki JavaScript, zarejestrowane wcześniej prognozy i później otwierane wyniki. Tych indywidualnych danych ani dzienników nie udostępniono. Do porównań historycznych służy [zestawienie zbiorcze](../validation/summary.json).

## Ochrona materiału

Dane robocze trzymaj poza repozytorium. Wersja pełna zachowuje w plikach własnego przebiegu również identyfikatory wierszy. Nie udostępniaj takich plików bez przeglądu. Sama zmiana identyfikatorów nie wyklucza dopasowania rzadkich zestawów cech do innych źródeł.
