# Walidacja River-SAR

[Obliczenia i testy](../README.md) · [Metoda](metoda.md) · [Podsumowanie historyczne](../validation/summary.json) · [Badanie w siedmiu krajach](https://riversar.org/assets/data/validation.json)

Poniższy tekst jest streszczeniem dla wydania publicznego. Oryginalne protokoły i pełne pliki dopasowania pozostają w archiwum. Ich skróty umożliwiają porównanie z zapisem sprzed oceny.

## Jak odczytywać wyniki

W prognozie otwartej po dobie uwzględnia się sprawy, w których odnalezienie nastąpiło **później niż po jednej dobie**. Model nie otrzymuje przyszłego czasu odnalezienia. Ważone pokrycie q50 to odsetek odnalezień od miejsca wejścia do prognozowanej mediany. W ramach jednego zdarzenia sprawy dzielą wagę. W trybie znanego czasu ocenia się osobno centralne przedziały rozkładu.

Dla wyników głównych zastosowano 10 000 losowań całych rzek ze zwracaniem. Każde losowanie rzeki wprowadza wszystkie jej sprawy z dotychczasowymi wagami. Różnice między modelami oblicza się parami dla tych samych obserwacji. Dolną i górną granicę przedziału 95% wyznaczają percentyle 2,5 i 97,5.

## Cztery etapy

1. **Pierwsza kontrola 2.0.** Parametry dopasowano na 112 sprawach z 33 rzek. Kontrola objęła 109 spraw, w tym 77 po dobie. Pokrycie q50 wyniosło 38,2% (95% CI 26,8–48,1%). Materiał kontrolny był wcześniej wykorzystywany podczas badań nad wersjami 1.x. Na tej samej próbie nie oceniano poprawki 2.1.
2. **Porównanie 2.1 i 2.0.** Zbadano nachylenie szerokiej składowej i dwuskładnikowy model czasu. Wśród 148 nowych spraw w historycznym zestawieniu po dobie pozostało 106. Odcinek q50 objął 69,5% odnalezień dla 2.1 i 58,6% dla 2.0. Zmiana modelu nie spełniła warunków przyjęcia.
3. **Wybór 2.2e.** Po ponownym odczycie źródeł bazę 341 spraw tworzyło 205 spraw z Polski i 136 zagranicznych. Część pochodziła z wcześniejszej walidacji. W siedmiu wariantach oceniono m.in. potraktowanie odległości umownych, kształt rozkładu i poprawkę dla wody stojącej zbiornika zaporowego. Zastosowano odkładanie całych rzek i test na późniejszych latach. Wybrany wariant 2.2e uwzględniał przegrody w wiarygodności przedziałowej i zmniejszał parametr zasięgu szerokiego na zbiorniku.
4. **Nowy ślepy test.** Po zamrożeniu zebrano nowe sprawy z siedmiu krajów. Drugi odczyt wykonano bez znajomości odległości z pierwszego. Rozbieżności poddano arbitrażowi. Przed oceną zamknięto wejścia i prognozy. Z 137 spraw 91 na 48 rzekach spełniało warunek po dobie. Obie wersje osiągnęły zgodność w q50, ale 2.0 była bliżej celu i uzyskała niższy średni CRPS.

Wdrożenie 2.2e wymagało co najmniej 80 spraw z 10 lub więcej rzek, zgodności q50 kandydata z 50% i braku wykazanego pogorszenia w CRPS lub Log. Ponadto odsetek dla q50 musiał być bliżej 50% niż w 2.0 albo, przy zgodności obu modeli, średni CRPS musiał być niższy w 2.2e. Ten ostatni warunek nie został spełniony. Kalkulator pozostał przy 2.0.

Na rzekach płynących średni CRPS po dobie wyniósł 6,030 km w 2.0 i 6,534 km w 2.2e (81 spraw). Na zbiornikach obniżył się z 2,260 do 0,720 km (10 spraw). Wynik dla tak małej grupy jest opisowy. Przeliczanie kwantyli wersji 2.0 za pomocą poprawki 2.2e nie ma uzasadnienia.

## Integralność archiwum i wydania

| Obiekt | SHA-256 |
| --- | --- |
| Zamrożenie 2.0 | `a48d8f977151e4098c1b2b921de2a8d34a81610779520d794fbec3988b1c2b07` |
| Zamrożenie 2.1 | `faa1ad8baaa596bf236fb518de39a9f9d841394185de5d9d628efec784fc1ec4` |
| Zamrożenie 2.2e | `81edfe49bc2320698b7fda31c1cac235a3efee9ace08cfd4c53d2dfc876200f9` |
| Protokół 2.0 | `113f9c9813ebde18ba3d09c33426849557cda24c1c3542011e5a14390ec9b7a0` |
| Protokół 2.1 | `adad705f43cdc2ece9bdf8a00c6d9973aefe9322c7b8a6d364e3a641e89e4bc4` |
| Protokół 2.2e | `b0b8fff3575a5474c75458847fb77aff7822957c20e592bef15906a1f48f84b3` |
| Parametry archiwalne 2.0 | `e33f5f5c0202596ff9fb552ef632423f5d238797bf0e75c0062dee5056e7e5d5` |
| Parametry archiwalne 2.1 | `2cde1ad776bea9cdf9c63b01a35be7d78495e1712f9a9de993bf686ef9346964` |
| Silnik publiczny 2.0 | `0e9ef1a8cf955ee97e99148402f5827775b83e36ad600b8e4cecf6ce436edf52` |
| Silnik publiczny 2.1 | `1ae1662c675a8c526fda5a4d8ec6abacc8d3c544e102f6d20c387840ba5ec522` |
| Wynik ślepego testu 2.2e | `99781154d9a7036028d74b0029bbef882a66ba78faf2a0c78ac8013f66a81010` |

Skrót zamrożenia odnosi się do uporządkowanego wykazu plików z ich sumami. Skróty pojedynczych protokołów dotyczą oryginalnych dokumentów. Odwołania w komentarzach zamrożonego kodu do protokołów i parametrów dotyczą struktury archiwum badawczego.

[Parametry 2.0](../parameters/2.0.json) i [2.1](../parameters/2.1.json) są publicznymi wyciągami parametrów obliczeniowych bez wykazu identyfikatorów. Pole `cohort_sha256` oznacza skrót listy kodów uczących zapisanej jako zwarty JSON w kolejności z archiwum. W chwili przygotowania wyciągu listy obu wersji były identyczne i wykluczały wcześniejszą kohortę kontrolną. Publiczny test porównuje zadeklarowane skróty. Ponowna kontrola składu próby wymaga archiwum.

Polecenie `python tools/verify.py` sprawdza odtworzenie silników w katalogu tymczasowym i porównuje wyniki numeryczne z Pythonem. Nie modyfikuje opublikowanych silników ani nie wymaga danych jednostkowych.
