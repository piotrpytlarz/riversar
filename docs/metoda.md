# Jak działa River-SAR

[Dokumentacja główna](../README.md) · [Uczenie i walidacja](trening.md)

## Co jest zmienną losową

Niech $X$ oznacza odległość od wejścia do miejsca późniejszego odnalezienia, mierzoną w kilometrach wzdłuż biegu rzeki. Próba obejmuje przypadki zakończone odnalezieniem. Z danych nie da się ustalić odsetka wszystkich zaginięć, które kończą się odnalezieniem.

Model zwraca dystrybuantę $F(x) = P(X \le x)$. Prawdopodobieństwo dla odcinka $(a,b]$ wynosi $F(b)-F(a)$. Przy przegrodach ma znaczenie, do którego przedziału włączony jest punkt graniczny.

## Dwa składniki

Przy znanym czasie $t$ w dobach model łączy składnik miejscowy i szeroki. Pierwszy to rozkład logarytmiczno-normalny. Drugi opisuje bardziej rozproszone odległości. Waga szerokiego składnika rośnie z sumą stopniodób. Dla temperatury wody $T_w$ oba kroki opisują wzory

$$
A = \max(t,10^{-4}) \max(T_w,1), \qquad
w = w_0 + (w_1-w_0)\Phi\left(\frac{\ln A-\ln\theta}{s}\right)
$$

$$
F_0(x) = (1-w)F_L(x) + w F_S(x).
$$

Symbol $\Phi$ oznacza dystrybuantę standardowego rozkładu normalnego. W wersji 2.0 logarytm odległości składnika szerokiego ma rozkład jednostajny na przedziale od $\ln a$ do $\ln b$ z dodanym szumem normalnym o odchyleniu $\tau$. W 2.1 gęstość przed rozmyciem jest proporcjonalna do $\exp(\kappa u)$, gdzie $u$ to logarytm odległości. Zerowa wartość $\kappa$ daje postać z 2.0.

Przepływ $Q$ w m³/s wpływa na górną granicę przed rozmyciem. Silnik stosuje $b_0(Q/300)^\beta$, dolne ograniczenie przepływu 0,5 m³/s i minimalny odstęp 0,5 między logarytmami granic. Wartość `upperLimitKm` nie jest końcem nośnika rozkładu.

## Czas i przegrody

Dla każdej wartości czasu silnik obcina i normalizuje rozkład przy $86{,}4 \cdot u_{max} \cdot (t + \Delta t)$ km. Stała $u_{max}=2$ m/s jest założeniem modelu. Najkrótszy czas obliczeniowy to 0,0001 doby. Zapas $\Delta t$ pochodzi z pola `timeSlackDays`.

Jeśli czasu nie znamy, silnik uśrednia dystrybuanty po możliwych czasach odnalezienia. W 2.0 czas ma jeden rozkład logarytmiczno-normalny, w 2.1 mieszaninę dwóch takich rozkładów. Dla sprawy otwartej po $d$ dobach zostają tylko czasy $t>d$. Stan odnalezienia i czas przebywania w wodzie są różnymi pojęciami. Model nie symuluje przemieszczania w kolejnych godzinach.

Dla przegród o odległościach $d_i$ i współczynnikach zatrzymania $r_i$ silnik stosuje

$$
F(x) = 1 - (1-F_{free}(x)) \prod_{d_i \le x}(1-r_i).
$$

Przy domyślnych ustawieniach jaz ma $r=0{,}15$, a zapora $r=0{,}85$. To stałe wspólne dla wielu rzek. Nie są pomiarem skuteczności konkretnej budowli. Pole `pReach` podaje modelowe prawdopodobieństwo dotarcia do przegrody, a `pStop` część masy rozkładu zatrzymaną w tym punkcie. Pole `r` można jawnie nadpisać w przedziale od 0 do 1.

## Kwantyle i kierunek odwrotny

Kwantyl $q_p$ to najmniejsza odległość, dla której $F(x)\ge p$. Obie implementacje wykonują 80 kroków wyszukiwania w skali logarytmicznej w przedziale od 0,0001 do 20 000 km. Granice obliczeniowe nie opisują długości konkretnej rzeki.

Funkcja `backward` w JS przyjmuje jednostajny rozkład możliwych wejść wzdłuż osi powyżej znaleziska. Dla każdego odcinka uwzględnia iloczyn szans przejścia przez wszystkie przegrody poniżej niego. Na końcu normalizuje wynik do `maxUpKm`, o ile podano tę granicę. Nie uwzględnia lokalnego rozkładu ludności, dostępności brzegów ani dopływów.

## Miary oceny

- **Do q50** to odsetek obserwacji nieprzekraczających prognozowanej mediany. **Pokrycie 50%** mierzy trafienie w środkowy przedział od q25 do q75. W pliku wyników są to dwa różne pola.
- **CRPS** całkuje kwadrat różnicy między dystrybuantą prognozy i funkcją skokową w obserwowanej odległości. Wynik ma jednostkę kilometrów.
- **Strata logarytmiczna** mierzy ujemny logarytm przy podstawie 2 z prawdopodobieństwa przedziału, do którego trafiła obserwacja. W implementacji prawdopodobieństwo jest ograniczone od dołu przez $10^{-9}$.
- **Przedziały 95%** dla oceny historycznej pochodzą z losowania całych rzek. Trzy liczby zapisane w tablicach porównań oznaczają kolejno oszacowanie, dolną i górną granicę. Nie są przedziałem lokalizacji dla pojedynczej sprawy.

Szczegóły progów i miar zawiera [ocena.py](../model-pipeline/rsar2/ocena.py). [Opis walidacji](walidacja.md) podaje reguły porównań i skróty pierwotnych protokołów. [README](../README.md) zawiera polecenia do odtworzenia obliczeń.
