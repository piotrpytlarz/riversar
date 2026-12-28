#!/usr/bin/env python3
"""River-SAR 2.1: rozkład odległości odnalezienia w dół rzeki od miejsca wejścia.

Wzorcowa implementacja w Pythonie, używana do strojenia na sprawach uczących. Ten sam rachunek
wykonuje silnik strony (`dist/assets/rsar-engine-2.1.js`); zgodność obu sprawdza test
`tests/engine-2.1.test.mjs`. Nowe sprawy ocenia silnik strony, nie ten plik.

Budowa jest taka jak w wersji 2.0 (`../rsar2/model.py`, tam pełny opis) z dwiema zmianami:

1. Rozkład szeroki może być pochylony. W wersji 2.0 ln x było równomierne między ln a i ln b(Q),
   więc mediana musiała leżeć w środku geometrycznym obu granic. Teraz gęstość ln x między granicami
   jest proporcjonalna do exp(κ · ln x), czyli gęstość odległości do x^(κ − 1); κ = 0 oddaje wersję 2.0.
   Brzegi są rozmyte tak samo (splot z rozkładem normalnym o odchyleniu τ), a dystrybuanta ma wzór
   zamknięty (`cdf_szerokiego`).

2. Czas do odnalezienia (potrzebny, gdy nie jest znany) ma dwa garby zamiast jednego:
   szybkie odnalezienia: ln t ~ N(m1, s1), z udziałem π(Tw) = 1 / (1 + exp(−(u0 + u1 · (Tw − 12)))),
   późniejsze:           ln t ~ N(m2 + c2 · (Tw − 12), s2), czyli tym wcześniej, im cieplejsza woda.
   Sprawa otwarta (minęło t dób, ciała nie odnaleziono): oba garby obcięte od dołu w t, a ich
   udziały przeliczone przez prawdopodobieństwo, że czas jest dłuższy niż t.

Trzecia zmiana dotyczy tylko strojenia (`dopasuj21.py`): przegrody i ograniczenie prędkości są częścią
funkcji wiarygodności, a nie dokładane dopiero w prognozie.

Bez zmian zostają: przełącznik według sumy stopniodób, składnik miejscowy, zależność górnej granicy od
przepływu, ograniczenie fizyczne x ≤ 86,4 · u_max · (t + zapas) i działanie przegród.
"""
from __future__ import annotations

import importlib.util
import math
import os

import numpy as np
from scipy.special import log_ndtr, ndtr

TU = os.path.dirname(os.path.abspath(__file__))
PLIK_MODELU_20 = os.path.join(os.path.dirname(TU), "rsar2", "model.py")


def _wczytaj_model_20():
    """Moduł wersji 2.0 (zamrożony, bez zmian) pod własną nazwą; stąd pochodzą części wspólne obu wersji."""
    spec = importlib.util.spec_from_file_location("model20", PLIK_MODELU_20)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


M20 = _wczytaj_model_20()
waga_szerokiego = M20.waga_szerokiego
granice_ln = M20.granice_ln
x_max_km = M20.x_max_km
kwantyl = M20.kwantyl

KAPPA_ZERO = 1e-4        # poniżej tej wartości |κ| liczy się jak zero (wzór dla κ ≠ 0 traci wtedy cyfry)
CZAS_N = 241             # liczba punktów całki po czasie, osobno dla każdego garbu
CZAS_Z_MAX = 6.0         # zakres całki w odchyleniach standardowych
CZAS_Z_ZAPAS = 2.0       # sprawa otwarta: całka sięga co najmniej tyle powyżej dolnej granicy
T_MIN_DOBY = M20.T_MIN_DOBY
NAZWY = M20.NAZWY + ("kappa",)
NAZWY_CZASU = ("u0", "u1", "m1", "s1", "m2", "c2", "s2")


def rozpakuj(th):
    """Wektor optymalizacji (11 liczb) -> słownik parametrów w jednostkach naturalnych."""
    p = M20.rozpakuj(th[:10])
    p["kappa"] = float(th[10])
    return p


def cdf_szerokiego(lx, la, lb, tau, kappa):
    """Dystrybuanta rozkładu szerokiego w punkcie ln x.

    U ma gęstość proporcjonalną do exp(κu) na odcinku [la, lb], a ln X = U + τZ, Z ~ N(0, 1). Całkowanie
    przez części daje, przy A = (ln x − la)/τ, B = (ln x − lb)/τ i G = exp(κ(lb − la)) − 1:
      F = Φ(B) + { exp(κ(ln x − la) + κ²τ²/2) · [Φ(A + κτ) − Φ(B + κτ)] − [Φ(A) − Φ(B)] } / G
    """
    A, B = (lx - la) / tau, (lx - lb) / tau
    if abs(kappa) < KAPPA_ZERO:
        return M20._cdf_szerokiego(lx, la, lb, tau)
    kt = kappa * tau
    # różnica dwóch dystrybuant liczona po tej stronie, po której obie są małe (bez utraty cyfr)
    ogon = np.where(B + kt > 0, ndtr(-(B + kt)) - ndtr(-(A + kt)), ndtr(A + kt) - ndtr(B + kt))
    srodek = np.where(B > 0, ndtr(-B) - ndtr(-A), ndtr(A) - ndtr(B))
    return ndtr(B) + (np.exp(kappa * (lx - la) + 0.5 * kt * kt) * ogon - srodek) / np.expm1(kappa * (lb - la))


def cdf_podstawowa(p, x, t_doby, tw, q, tw_min=1.0):
    """F0: mieszanina bez ograniczenia fizycznego i bez przegród. x może być wektorem."""
    lx = np.log(np.maximum(np.asarray(x, dtype=float), 1e-12))
    w = waga_szerokiego(p, t_doby, tw, tw_min)
    la, lb = granice_ln(p, q)
    return (1.0 - w) * ndtr((lx - p["muL"]) / p["sL"]) + w * cdf_szerokiego(lx, la, lb, p["tau"], p["kappa"])


def cdf(p, x, t_doby, tw, q, przegrody=None, u_max_ms=None, tw_min=1.0, zapas_czasu=0.0):
    """Pełna dystrybuanta przy znanym czasie t [doby]; przegrody: lista (odległość_km, r) rosnąco."""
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


# ---------- czas do odnalezienia ----------

def udzial_szybkich(pt, tw):
    """π(Tw): udział garbu szybkich odnalezień w dniu wejścia."""
    return 1.0 / (1.0 + math.exp(-(pt["u0"] + pt["u1"] * (float(tw) - 12.0))))


def garby(pt, tw):
    """[(udział, średnia ln t, odchylenie ln t)] dla obu garbów."""
    pi = udzial_szybkich(pt, tw)
    return [(pi, pt["m1"], pt["s1"]), (1.0 - pi, pt["m2"] + pt["c2"] * (float(tw) - 12.0), pt["s2"])]


def wezly_garbu(z_od):
    """Punkty z i wagi (suma 1) całki po rozkładzie normalnym obciętym od dołu w z_od (wzór trapezów)."""
    z_od = max(float(z_od), -CZAS_Z_MAX)
    z_do = max(CZAS_Z_MAX, z_od + CZAS_Z_ZAPAS)
    z = np.array([z_od + (z_do - z_od) * i / (CZAS_N - 1) for i in range(CZAS_N)])
    w = np.exp(-0.5 * (z * z - z_od * z_od))
    w[0] *= 0.5
    w[-1] *= 0.5
    return z, w / w.sum()


def czasy_calki(pt, tw, t_od=0.0):
    """Czasy [doby] i wagi w punktach całki po czasie dłuższym niż t_od (0 = dzień wejścia)."""
    skl = garby(pt, tw)
    otwarta = bool(t_od and t_od > 0)
    z_od = [(math.log(max(float(t_od), T_MIN_DOBY)) - mu) / s if otwarta else -math.inf for _, mu, s in skl]
    # logarytm udziału garbu wśród czasów dłuższych niż t_od, przesunięty o największy (żeby nie zaniknął)
    lw = [math.log(max(udz, 1e-300)) + (float(log_ndtr(-z)) if otwarta else 0.0) for (udz, _, _), z in zip(skl, z_od)]
    naj = max(lw)
    udzialy = [math.exp(v - naj) for v in lw]
    suma = sum(udzialy)
    t, w = [], []
    for (_, mu, s), z, u in zip(skl, z_od, udzialy):
        zz, ww = wezly_garbu(z)
        t.append(np.exp(mu + s * zz))
        w.append(ww * (u / suma))
    return np.concatenate(t), np.concatenate(w)


def udzial_szerokiego_otwarte(p, pt, tw, t_od, tw_min=1.0):
    """Średni udział rozkładu szerokiego po czasach dłuższych niż t_od (ta sama całka co w dystrybuancie)."""
    t, wz = czasy_calki(pt, tw, t_od)
    return float(wz @ waga_szerokiego(p, t, tw, tw_min))


def udzial_szerokiego_bez_czasu(p, pt, tw, tw_min=1.0):
    """Średni udział rozkładu szerokiego w dniu wejścia: wzór zamknięty (do sprawdzania całki)."""
    ln_tw, w1 = math.log(max(float(tw), tw_min)), max(p["w1"], p["w0"])
    return sum(
        udz * (p["w0"] + (w1 - p["w0"]) * float(ndtr((mu + ln_tw - math.log(p["theta"])) / math.sqrt(p["s"] ** 2 + s ** 2))))
        for udz, mu, s in garby(pt, tw)
    )


def cdf_bez_czasu(p, pt, x, tw, q, przegrody=None, u_max_ms=None, tw_min=1.0, zapas_czasu=0.0, t_od=0.0):
    """Dystrybuanta, gdy czas do odnalezienia nie jest znany: średnia po rozkładzie czasu.

    t_od > 0: sprawa otwarta (po t_od dobach ciała nie odnaleziono); średnia tylko po czasach dłuższych niż t_od.
    """
    skalar = np.ndim(x) == 0
    x = np.atleast_1d(np.asarray(x, dtype=float))
    t, wz = czasy_calki(pt, tw, t_od)
    w = waga_szerokiego(p, t, tw, tw_min)
    la, lb = granice_ln(p, q)
    lx = np.log(np.maximum(x, 1e-12))
    fl = ndtr((lx - p["muL"]) / p["sL"])
    fs = cdf_szerokiego(lx, la, lb, p["tau"], p["kappa"])
    f = (1.0 - w)[:, None] * fl[None, :] + w[:, None] * fs[None, :]
    if u_max_ms:
        xm = 86.4 * u_max_ms * (np.maximum(t, T_MIN_DOBY) + zapas_czasu)
        lxm = np.log(xm)
        fm = (1.0 - w) * ndtr((lxm - p["muL"]) / p["sL"]) + w * cdf_szerokiego(lxm, la, lb, p["tau"], p["kappa"])
        f = np.where(x[None, :] >= xm[:, None], 1.0, f / np.maximum(fm, 1e-300)[:, None])
    f = wz @ f
    if przegrody:
        s = 1.0 - f
        for d, r in przegrody:
            s = np.where(x >= d, s * (1.0 - r), s)
        f = 1.0 - s
    return float(f[0]) if skalar else f
