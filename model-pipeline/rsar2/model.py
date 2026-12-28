#!/usr/bin/env python3
"""River-SAR 2.0: rozkład odległości odnalezienia w dół rzeki od miejsca wejścia.

Wzorcowa implementacja w Pythonie, używana do strojenia na sprawach uczących.
Ten sam rachunek wykonuje silnik strony (`dist/assets/rsar-engine.js`); zgodność
obu sprawdza test `tests/engine.test.mjs`. Sprawy kontrolne ocenia
silnik strony, nie ten plik.

Budowa (jawna, bez losowania):

  ADD      = t · max(Tw, tw_min)                      suma stopniodób [°C·doba]
  w        = w0 + (w1 − w0) · Φ((ln ADD − ln θ) / s)  udział rozkładu szerokiego
  miejscowy: ln x ~ N(μL, σL)                         odnalezienie przy miejscu wejścia
  szeroki:   ln x ~ U(ln a, ln b(Q)) ⊕ N(0, τ)        równomiernie w skali logarytmicznej
                                                      między a i b(Q), z rozmytymi brzegami
             b(Q) = b0 · (Q / Q0)^β                   z wielkością rzeki rośnie tylko górna granica
  F0(x)    = (1 − w) · F_L(x) + w · F_S(x)

  ograniczenie fizyczne: ciało nie wyprzedzi wody, więc x ≤ x_max = 86,4 · u_max · (t + zapas);
      F1(x) = F0(x) / F0(x_max) dla x < x_max, 1 powyżej. „Zapas” to niedokładność zapisu czasu:
      1 doba, tak samo dla spraw ze zbioru i w kalkulatorze (czas bywa zaokrąglony do doby albo
      błędnie przepisany). Silnik przyjmuje zapas jako daną wejściową; bez niej liczy bez zapasu.
  przegrody (zapory, jazy) w odległościach d1 < d2 < …, każda zatrzymuje z prawdopodobieństwem r_k:
      S2(x) = S1(x) · Π_{d_k ≤ x} (1 − r_k); zatrzymana masa leży w punkcie d_k

Gdy czas nie jest znany (ocena „znany tylko dzień wejścia”), rozkład uśrednia się po
rozkładzie czasu do odnalezienia, ln t ~ N(a0 + a1 · (Tw − 12), σT). Całka liczona jest
wzorem trapezów na 241 równo rozstawionych punktach z od −6 do 6 (wagi proporcjonalne do
gęstości normalnej); kwadratura Gaussa-Hermite'a o 41 węzłach myliła się tu o blisko 0,01
w udziale rozkładu szerokiego, bo przełącznik jest węższy niż odstęp jej węzłów.

Sprawa otwarta (minęło t dób, ciała nie odnaleziono): ta sama średnia, ale tylko po czasach
dłuższych niż t (`cdf_bez_czasu(..., t_od=t)`). To jest pytanie kalkulatora „gdzie szukać”;
rozkład przy znanym czasie odpowiada na inne: „ciało odnaleziono po t dobach; jak daleko”.
Całka: wzór trapezów na tylu samo punktach, od z odpowiadającego t do 6 (albo o 2 powyżej
dolnej granicy, gdy ta leży blisko 6 lub dalej), skrajne punkty z połową wagi.

Wybór tej budowy i wszystkie liczby pochodzą wyłącznie ze spraw uczących
(`dopasuj.py`, opis wyboru w `PROTOKOL.md`).
"""
from __future__ import annotations

import math

import numpy as np
from scipy.special import ndtr

Q0 = 300.0           # przepływ odniesienia [m3/s], tylko do skalowania
X_MIN_KM = 0.05      # najmniejsza odległość rozróżniana w danych (50 m)
B_MIN_ODSTEP = 0.5   # górna granica nie schodzi poniżej ln a + 0,5
C_NORM = 0.3989422804014327
NAZWY = ("muL", "ln_sL", "logit_w0", "logit_w1", "ln_theta", "ln_s", "ln_a", "ln_rozpietosc", "beta", "ln_tau")

CZAS_N, CZAS_Z_MAX = 241, 6.0   # całka po czasie: liczba punktów i zakres z
CZAS_Z_ZAPAS = 2.0              # sprawa otwarta: całka sięga co najmniej tyle powyżej dolnej granicy
T_MIN_DOBY = 1e-4               # najkrótszy czas w rachunku (kilka sekund), chroni logarytm


def wezly_czasu():
    """Punkty z i wagi (suma 1) całki po rozkładzie czasu. Ten sam przepis ma silnik strony."""
    z = np.array([-CZAS_Z_MAX + 2.0 * CZAS_Z_MAX * i / (CZAS_N - 1) for i in range(CZAS_N)])
    w = np.exp(-0.5 * z * z)
    return z, w / w.sum()


_Z, _WZ = wezly_czasu()


def wezly_czasu_od(z_od):
    """Punkty z i wagi (suma 1) całki po rozkładzie czasu obciętym od dołu w z_od.

    Dla z_od ≤ −CZAS_Z_MAX oddaje punkty rachunku „czas nieznany”. Ten sam przepis ma silnik strony.
    """
    if not z_od > -CZAS_Z_MAX:
        return _Z, _WZ
    z_do = max(CZAS_Z_MAX, z_od + CZAS_Z_ZAPAS)
    z = np.array([z_od + (z_do - z_od) * i / (CZAS_N - 1) for i in range(CZAS_N)])
    w = np.exp(-0.5 * (z * z - z_od * z_od))
    w[0] *= 0.5
    w[-1] *= 0.5
    return z, w / w.sum()


def _phi(u):
    return C_NORM * np.exp(-0.5 * u * u)


def _calka_phi(u):
    """∫ Φ = u·Φ(u) + φ(u)."""
    return u * ndtr(u) + _phi(u)


def _sigm(v):
    return 1.0 / (1.0 + math.exp(-v))


def rozpakuj(th):
    """Wektor optymalizacji -> słownik parametrów w jednostkach naturalnych."""
    th = [float(v) for v in th]
    ln_a = th[6]
    return {
        "muL": th[0],
        "sL": math.exp(th[1]),
        "w0": _sigm(th[2]),
        "w1": _sigm(th[3]),
        "theta": math.exp(th[4]),
        "s": math.exp(th[5]),
        "a_km": math.exp(ln_a),
        "b0_km": math.exp(ln_a + math.exp(th[7])),
        "beta": th[8],
        "tau": math.exp(th[9]),
    }


def spakuj(p):
    def logit(v):
        v = min(max(v, 1e-9), 1 - 1e-9)
        return math.log(v / (1 - v))

    ln_a = math.log(p["a_km"])
    return np.array([
        p["muL"], math.log(p["sL"]), logit(p["w0"]), logit(p["w1"]), math.log(p["theta"]), math.log(p["s"]),
        ln_a, math.log(math.log(p["b0_km"]) - ln_a), p["beta"], math.log(p["tau"]),
    ])


def add_stopniodoby(t_doby, tw, tw_min=1.0):
    return np.maximum(np.asarray(t_doby, dtype=float), T_MIN_DOBY) * np.maximum(np.asarray(tw, dtype=float), tw_min)


def waga_szerokiego(p, t_doby, tw, tw_min=1.0):
    z = np.log(add_stopniodoby(t_doby, tw, tw_min))
    w1 = max(p["w1"], p["w0"])
    return p["w0"] + (w1 - p["w0"]) * ndtr((z - math.log(p["theta"])) / p["s"])


def granice_ln(p, q):
    """(ln a, ln b(Q)) rozkładu szerokiego."""
    la = math.log(p["a_km"])
    lb = math.log(p["b0_km"]) + p["beta"] * np.log(np.maximum(np.asarray(q, dtype=float), 0.5) / Q0)
    return la, np.maximum(lb, la + B_MIN_ODSTEP)


def _cdf_szerokiego(lx, la, lb, tau):
    return tau * (_calka_phi((lx - la) / tau) - _calka_phi((lx - lb) / tau)) / (lb - la)


def _pdf_szerokiego(lx, la, lb, tau):
    return (ndtr((lx - la) / tau) - ndtr((lx - lb) / tau)) / (lb - la)


def cdf_podstawowa(p, x, t_doby, tw, q, tw_min=1.0):
    """F0: mieszanina bez ograniczenia fizycznego i bez przegród. x może być wektorem."""
    lx = np.log(np.maximum(np.asarray(x, dtype=float), 1e-12))
    w = waga_szerokiego(p, t_doby, tw, tw_min)
    la, lb = granice_ln(p, q)
    return (1.0 - w) * ndtr((lx - p["muL"]) / p["sL"]) + w * _cdf_szerokiego(lx, la, lb, p["tau"])


def gestosc_ln(p, x, t_doby, tw, q, tw_min=1.0):
    """Gęstość F0 względem ln x (do funkcji wiarygodności)."""
    lx = np.log(np.maximum(np.asarray(x, dtype=float), 1e-12))
    w = waga_szerokiego(p, t_doby, tw, tw_min)
    la, lb = granice_ln(p, q)
    return (1.0 - w) * _phi((lx - p["muL"]) / p["sL"]) / p["sL"] + w * _pdf_szerokiego(lx, la, lb, p["tau"])


def x_max_km(t_doby, u_max_ms, zapas_czasu=0.0):
    """Najdalej, dokąd woda o prędkości u_max dopłynie w czasie t (+ zapas na niedokładność zapisu czasu)."""
    return 86.4 * u_max_ms * (max(float(t_doby), T_MIN_DOBY) + zapas_czasu)


def cdf(p, x, t_doby, tw, q, przegrody=None, u_max_ms=None, tw_min=1.0, zapas_czasu=0.0):
    """Pełna dystrybuanta przy znanym czasie t [doby].

    przegrody: lista (odległość_km, r) posortowana rosnąco; r = prawdopodobieństwo zatrzymania.
    """
    x = np.asarray(x, dtype=float)
    f = cdf_podstawowa(p, x, t_doby, tw, q, tw_min)
    if u_max_ms:
        xm = x_max_km(t_doby, u_max_ms, zapas_czasu)
        fm = float(cdf_podstawowa(p, xm, t_doby, tw, q, tw_min))
        f = np.where(x >= xm, 1.0, f / max(fm, 1e-300))
    if przegrody:
        s = 1.0 - f
        for d, r in przegrody:
            s = np.where(x >= d, s * (1.0 - r), s)
        f = 1.0 - s
    return f


def czasy_calki(pt, tw, t_od=0.0):
    """Czasy [doby] i wagi w punktach całki dla ln t ~ N(a0 + a1·(Tw − 12), sT), t > t_od."""
    mu = pt["a0"] + pt["a1"] * (float(tw) - 12.0)
    z_od = (math.log(max(float(t_od), T_MIN_DOBY)) - mu) / pt["sT"] if t_od and t_od > 0 else -math.inf
    z, w = wezly_czasu_od(z_od)
    return np.exp(mu + pt["sT"] * z), w


def udzial_szerokiego_otwarte(p, pt, tw, t_od, tw_min=1.0):
    """Średni udział rozkładu szerokiego w sprawie otwartej od t_od dób (ta sama całka co w dystrybuancie)."""
    t, wz = czasy_calki(pt, tw, t_od)
    return float(wz @ waga_szerokiego(p, t, tw, tw_min))


def udzial_szerokiego_bez_czasu(p, pt, tw, tw_min=1.0):
    """Średni udział rozkładu szerokiego przy nieznanym czasie: wzór zamknięty (do sprawdzania całki)."""
    mu = pt["a0"] + pt["a1"] * (float(tw) - 12.0) + math.log(max(float(tw), tw_min))
    w1 = max(p["w1"], p["w0"])
    return p["w0"] + (w1 - p["w0"]) * float(ndtr((mu - math.log(p["theta"])) / math.sqrt(p["s"] ** 2 + pt["sT"] ** 2)))


def cdf_bez_czasu(p, pt, x, tw, q, przegrody=None, u_max_ms=None, tw_min=1.0, zapas_czasu=0.0, t_od=0.0):
    """Dystrybuanta, gdy czas do odnalezienia nie jest znany: średnia po rozkładzie czasu.

    t_od > 0: sprawa otwarta, czyli wiadomo, że po t_od dobach ciała nie odnaleziono; średnia
    obejmuje wtedy tylko czasy dłuższe niż t_od.
    Rachunek jest ten sam co w `cdf`, tylko dla wszystkich punktów całki naraz.
    """
    skalar = np.ndim(x) == 0
    x = np.atleast_1d(np.asarray(x, dtype=float))
    t, wz = czasy_calki(pt, tw, t_od)
    w = waga_szerokiego(p, t, tw, tw_min)
    la, lb = granice_ln(p, q)
    lx = np.log(np.maximum(x, 1e-12))
    fl = ndtr((lx - p["muL"]) / p["sL"])
    fs = _cdf_szerokiego(lx, la, lb, p["tau"])
    f = (1.0 - w)[:, None] * fl[None, :] + w[:, None] * fs[None, :]
    if u_max_ms:
        xm = 86.4 * u_max_ms * (np.maximum(t, T_MIN_DOBY) + zapas_czasu)
        lxm = np.log(xm)
        fm = (1.0 - w) * ndtr((lxm - p["muL"]) / p["sL"]) + w * _cdf_szerokiego(lxm, la, lb, p["tau"])
        f = np.where(x[None, :] >= xm[:, None], 1.0, f / np.maximum(fm, 1e-300)[:, None])
    f = wz @ f
    if przegrody:
        s = 1.0 - f
        for d, r in przegrody:
            s = np.where(x >= d, s * (1.0 - r), s)
        f = 1.0 - s
    return float(f[0]) if skalar else f


def kwantyl(funkcja_cdf, q, lo=1e-4, hi=20000.0):
    """Najmniejsze x z F(x) ≥ q (bisekcja w skali logarytmicznej; działa także przy skokach na przegrodach)."""
    a, b = math.log(lo), math.log(hi)
    if float(funkcja_cdf(lo)) >= q:
        return lo
    for _ in range(80):
        m = 0.5 * (a + b)
        if float(funkcja_cdf(math.exp(m))) >= q:
            b = m
        else:
            a = m
    return math.exp(b)
