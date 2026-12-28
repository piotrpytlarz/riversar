# River-SAR

**Statystyczny model odległości odnalezienia wzdłuż rzeki** · JavaScript i Python · wersje 2.0 i 2.1

[Kalkulator](https://riversar.org/) · [Mapy](https://riversar.org/mapy/) · [Walidacja](docs/walidacja.md) · [Uczenie na własnych danych](docs/trening.md) · [English overview](docs/english.md)

River-SAR opisuje, jak daleko w dół rzeki od miejsca wejścia do wody odnajdywano ciało w sprawach zakończonych odnalezieniem. Z czasu, temperatury wody, przepływu i położenia przegród model wyznacza **rozkład odległości w kilometrach wzdłuż koryta**. Można z niego odczytać medianę, kwantyle i prawdopodobieństwo, że odległość mieści się w określonym odcinku.

> **Granica zastosowania**
>
> Wynik dotyczy miejsca późniejszego odnalezienia. Model nie ustala aktualnej pozycji osoby, jej stanu, szans przeżycia ani szans powodzenia akcji. Nie opisuje też prawdopodobieństwa dostrzeżenia ciała przez zespół. Sam kwantyl nie uzasadnia przerwania poszukiwań ani wykluczenia odcinka rzeki.

| Wersja | Zastosowanie | Kod i parametry |
| --- | --- | --- |
| **2.0** | Domyślna. Ten sam silnik działa w kalkulatorze River-SAR. | [JavaScript](dist/assets/rsar-engine.js) · [Python](model-pipeline/rsar2/model.py) · [parametry](parameters/2.0.json) |
| **2.1** | Wariant badawczy. W późniejszym teście mediana po jednej dobie wypadła gorzej. | [JavaScript](dist/assets/rsar-engine-2.1.js) · [Python](model-pipeline/rsar21/model21.py) · [parametry](parameters/2.1.json) |

W komentarzu źródłowym 2.1 zachowano wcześniejszy plan zmiany wersji na stronie. Ostateczny wybór po teście to 2.0.

Repozytorium zawiera obie implementacje, gotowe parametry, algorytmy dopasowania, ocenę statystyczną, testy i publiczne streszczenia protokołów. Oprogramowanie działa lokalnie. Obliczenia nie wymagają kluczy API, dostępu do serwera River-SAR ani dostępu do dokumentacji spraw.

## Pierwsze obliczenie

Pobierz publiczne wydanie i przejdź do katalogu z plikiem `package.json`. Wystarczy Node.js 22 lub nowszy. Silnik JavaScript nie wymaga instalacji pakietów.

```sh
node tools/predict.mjs examples/open.json
```

[Przykład](examples/open.json) jest fikcyjny. Po jednej dobie nie doszło do odnalezienia. Temperatura wody wynosi 12°C, przepływ 300 m³/s, a 12 km w dół rzeki znajduje się jaz.

```json
{
  "twC": 12,
  "qM3s": 300,
  "notFoundDays": 1,
  "barriers": [{"dKm": 12, "type": "jaz"}]
}
```

| Kwantyl | River-SAR 2.0 | River-SAR 2.1 |
| --- | ---: | ---: |
| 25% | 0,87 km | 1,16 km |
| Mediana | 3,48 km | 4,89 km |
| 75% | 12,00 km | 13,55 km |
| 90% | 29,78 km | 31,78 km |

W wersji 2.0 model przypisuje połowę prawdopodobieństwa odległościom do około 3,48 km. To opis rozkładu dla podanych warunków. Przy jazie dystrybuanta skacze, dlatego kwantyl 75% wypada dokładnie na 12. kilometrze. Dla punktu skokowego skumulowane prawdopodobieństwo może przekroczyć zadany poziom.

## Trzy pytania o czas

| Pytanie | Dane wejściowe | Co liczy silnik |
| --- | --- | --- |
| Co wiadomo w chwili wejścia? | Pomiń oba pola czasu. | Średnią po modelowym rozkładzie czasu do odnalezienia. |
| Minęła doba bez odnalezienia. Jak rozkłada się odległość? | `notFoundDays: 1` | Średnią tylko po czasach dłuższych niż jedna doba. |
| Odnalezienie nastąpiło po dobie. Jak daleko mogło być? | `tDays: 1` | Rozkład warunkowy dla znanego czasu. To pytanie retrospektywne. |

Nie przekazuj razem `tDays` i `notFoundDays`. W trybie otwartej sprawy podstawienie czasu, który upłynął, w miejsce znanego czasu odnalezienia zmienia pytanie i wynik.

```sh
node tools/predict.mjs examples/open.json 2.1
node tools/predict.mjs examples/known.json 2.0
node tools/predict.mjs examples/upstream.json 2.0 up
```

Tryb `up` pozwala zbadać odwrotne pytanie o możliwą odległość miejsca wejścia w górę rzeki od znaleziska. Zakłada jednostajny rozkład a priori wzdłuż osi rzeki. Wynik jest wrażliwy na to założenie i na przegrody. Przytoczone niżej wyniki testów dotyczą kierunku w dół rzeki.

## Interfejs

| Pole | Jednostka i znaczenie |
| --- | --- |
| `twC` | Wymagana temperatura **wody** w °C. |
| `qM3s` | Wymagany dodatni przepływ w m³/s. |
| `tDays` | Znany czas do odnalezienia w dobach, liczba nieujemna lub `null`. |
| `notFoundDays` | Liczba dób bez odnalezienia, wyłącznie w dół rzeki. Można podać ułamek doby. |
| `barriers` | Lista przegród w dół rzeki. Każda zawiera dodatnią odległość `dKm` i `type` o wartości `jaz` albo `zapora`. |
| `timeSlackDays` | Zapas czasu w ograniczeniu fizycznym. Domyślnie 0. W ocenie archiwalnych danych z niedokładną godziną używano jednej doby. |
| `barriersUp`, `maxUpKm` | Przegrody i maksymalna odległość w górę rzeki w wariancie `up` w JavaScript. |

W próbie uczącej temperatura wynosiła **2,38–23,84°C**, przepływ **9,52–7650 m³/s**, a zarejestrowany czas do odnalezienia **0,05–480 dób**. Obliczenia poza tymi zakresami są ekstrapolacją. Program wiersza poleceń JS sygnalizuje je w `outsideTrainingRange`. Pusta lista nie jest oceną wiarygodności konkretnego wyniku.

### JavaScript w Node.js i przeglądarce

```js
const engine = require("./dist/assets/rsar-engine.js");
const d = engine.forecast({twC: 12, qM3s: 300, notFoundDays: 1,
                           barriers: [{dKm: 12, type: "jaz"}]});
console.log(d.q.med);                 // mediana w km
console.log(d.cdf(10));               // P(X <= 10 km)
console.log(d.cdf(10) - d.cdf(2));    // P(2 km < X <= 10 km)
console.log(d.quantile(0.9));         // kwantyl 90%
```

W przeglądarce załaduj jeden z plików silnika zwykłym znacznikiem `<script>`. Ten sam interfejs jest dostępny jako `window.RSAR.engine`. Drugi plik używa tej samej nazwy globalnej. W Node.js przy porównaniu wersji zachowaj osobne wartości zwrócone przez `require`.

Funkcja `distribution` zwraca dystrybuantę, funkcję kwantylową i parametry rozkładu. Funkcja `forecast` dołącza siedem kwantyli w polu `q`. Funkcja `backward` obsługuje kierunek odwrotny. Szczegóły opisuje [nota o metodzie](docs/metoda.md).

### Python

Zalecane środowisko to Python 3.12. Zależności obliczeniowe stanowią NumPy i SciPy.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python riversar.py examples/open.json
python riversar.py examples/open.json --version 2.1
```

W PowerShell środowisko aktywuje się poleceniem `.venv\Scripts\Activate.ps1`. Z katalogu repozytorium można też wywołać klasę bezpośrednio.

```python
from riversar import RiverSAR

model = RiverSAR("2.0")
x = dict(twC=12, qM3s=300, notFoundDays=1, barriers=[{"dKm": 12, "type": "jaz"}])
print(model.forecast(**x)["med"])
print(model.distribution(**x)(10))
```

## Wynik najnowszego testu

**W kalkulatorze pozostaje wersja 2.0.** Po zamrożeniu kandydata 2.2e oceniono 137 nowych spraw na 76 rzekach w siedmiu krajach. Do głównego porównania zakwalifikowano 91 spraw z 48 rzek, w których poszukiwania trwały ponad dobę. Odcinki q50, q75 i q90 wersji 2.0 objęły odpowiednio **51,1%, 80,3% i 93,2%** odnalezień. Wszystkie trzy przedziały ufności obejmowały wartości nominalne.

| Po jednej dobie | 2.0 | 2.2e |
| --- | ---: | ---: |
| Do q50 | 51,1% | 43,2% |
| Do q75 | 80,3% | 54,5% |
| Do q90 | 93,2% | 87,1% |
| CRPS [km] | 5,602 | 5,873 |
| Log [bit] | 3,053 | 3,098 |

W obu miarach błędu mniejsza wartość oznacza lepszą prognozę. Różnice CRPS i Log były niejednoznaczne statystycznie. O wyborze wersji przesądziła [reguła ustalona przed testem](docs/walidacja.md). To repozytorium zawiera kod dwóch pierwszych wersji 2.x. Wyniki porównania z kandydatem 2.2e są dostępne w [publikacji zbiorczej](https://riversar.org/assets/data/validation.json).

## Historyczne porównanie 2.0 i 2.1

W obu wersjach parametry dopasowano na **112 sprawach z 33 rzek**. Sprawy dotyczące tego samego zdarzenia dzieliły wagę. Suma wag wyniosła 110. Sprawdzian wewnętrzny odkładał za każdym razem całą rzekę. W niezależnej od strojenia ocenie potrzebne są inne sprawy.

![Wyniki prognozy mediany po dobie. Pierwszy test 2.0 dał 38,2%, drugi test 2.0 dał 58,6%, a 2.1 dał 69,5%.](docs/kalibracja.svg)

**Jak czytać wykres.** W dobrze skalibrowanym modelu około 50% odnalezień powinno wypadać w odległości nieprzekraczającej prognozowanej mediany. Wartość poniżej 50% wskazuje na zbyt krótkie odcinki, a powyżej 50% na zbyt długie. Przedziały niepewności uwzględniają grupowanie spraw według rzek.

Pierwszy test 2.0 obejmował 109 spraw. Po jednej dobie bez odnalezienia zostało 77. Wynik 38,2% pomógł określić cel poprawki 2.1. Z tego powodu tej samej próby nie użyto do potwierdzenia skuteczności poprawki.

Kolejny test objął **148 spraw z 84 rzek**. Po dobie bez odnalezienia do porównania kwalifikowało się 106 spraw z 70 rzek. Tabela dotyczy dokładnie tej podgrupy. Odsetki są ważone.

| Miara po jednej dobie | 2.0 | 2.1 | Punkt odniesienia¹ |
| --- | ---: | ---: | ---: |
| Do kwantyla 50% | 58,6% | 69,5% | 64,8% |
| Do kwantyla 75% | 81,0% | 86,7% | 88,6% |
| Do kwantyla 90% | 96,2% | 96,2% | 96,2% |
| CRPS, km ↓ | 6,404 | 6,648 | 7,641 |
| Strata logarytmiczna, bity ↓ | 3,238 | 3,293 | 3,476 |

¹ Empiryczny rozkład odległości w próbie uczącej wśród spraw trwających ponad dobę. Strzałka w dół oznacza miary, dla których mniejsza wartość jest lepsza.

**Dlaczego domyślnie 2.0?** W porównaniu z 2.1 jej mediana była bliżej celu. Dla 2.0 przedział 95% wynosił 47,8–69,4%, a dla 2.1 wynosił 58,5–79,6%. Przedział dla różnicy CRPS między wersjami obejmował zero. Nie ma podstaw do stwierdzenia przewagi jednej wersji w każdych warunkach.

[Agregaty pierwszych dwóch testów](validation/summary.json) · [Cztery etapy i skróty SHA-256](docs/walidacja.md)

## Co można odtworzyć

| Zadanie | Zakres publicznego wydania |
| --- | --- |
| Obliczyć prognozę dla własnych warunków | Tak, z parametrami obu wersji. |
| Porównać Python i JavaScript | Tak, 425 konfiguracji na wersję, w tym przypadki z przegrodami i z nieznanym czasem. |
| Przećwiczyć uczenie i niezależną ocenę | Tak, na wygenerowanych danych lub na własnej tabeli w opisanym formacie. |
| Odtworzyć od początku historyczne dopasowanie i ocenę każdego rekordu | Wymaga oryginalnych tabel, których to wydanie nie zawiera. |

```sh
node --test tests/*.test.mjs
python -m unittest discover -s tests -v
python tools/verify.py
python tools/train.py examples/train.json --run demo
python tools/evaluate.py examples/test.json --parameters runs/demo
```

Skrypt `tools/verify.py` przelicza wzorce w katalogu tymczasowym i sprawdza zgodność z dołączonymi silnikami. Przebieg `demo` jest fikcyjny. Wyniki trafiają do osobnego katalogu `runs/demo/`. [Instrukcja treningu](docs/trening.md) opisuje pełną walidację, dobór próby i format rekordów.

## Prywatność i zakres publikacji

[Mapy serwisu River-SAR](https://riversar.org/mapy/) są dostępne osobno. Publiczne wydanie kodu nie zawiera map spraw, tabel osób, dat zdarzeń, ich lokalizacji ani odnośników do doniesień jednostkowych. Wszystkie wejścia w `examples/` są syntetyczne. Plik `validation/summary.json` obejmuje wyłącznie statystyki zbiorcze historycznych porównań z co najmniej 10 spraw i 10 rzek na horyzont.

Rozdzielenie prognoz od obserwacji i wstrzymanie publikacji indywidualnych rekordów chroni prywatność osób oraz wartość kontrolną testu. W zgłoszeniach używaj tylko sztucznych przykładów. Zbiory własne przechowuj poza repozytorium.

## Status publikacji

Kod jest dostępny do wglądu. Dla tej osobnej publikacji badawczej nie określono licencji na kod. Informację tę zapisano również w [`package.json`](package.json).
