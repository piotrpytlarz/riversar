#!/usr/bin/env python3
"""River-SAR 2.0: punktacja prognoz. Jeden zestaw funkcji dla sprawdzianu na sprawach
uczących (`dopasuj.py`) i dla testu na sprawach kontrolnych (`backtest_ocena.py`).

Miary (im mniej, tym lepiej, poza pokryciem):
  CRPS [km]         całka z (F(x) − 1[x ≥ obs])² po odległości; dla prognozy punktowej równa błędowi bezwzględnemu
  punktacja log.    −log2 prawdopodobieństwa przedziału odległości, w którym leży odnalezienie [bity].
                    Przedziały są lewostronnie otwarte, (a, b]: sprawa leżąca dokładnie na progu należy do
                    przedziału, który się na nim kończy, tak jak liczy dystrybuanta F(x) = P(X ≤ x).
                    Ma to znaczenie tylko dla rozkładów ze skokami (rozkład empiryczny: odległości w opisach
                    spraw są zaokrąglane do 0,5, 1, 2 km…). Wariant [a, b) służy do sprawdzenia wrażliwości.
  strata kwantylowa średnia z 5 poziomów (5, 25, 50, 75, 95%), pozwala porównać modele, które podają tylko kwantyle
  błąd mediany      |mediana prognozy − obs| [km], średni (MAE) i środkowy (MedAE, tylko dla ciągłości z wcześniejszymi raportami)
  pokrycie          odsetek spraw w przedziałach 50, 80 i 90% (ma być równy nazwie przedziału)
  pokrycie od miejsca wejścia
                    odsetek spraw z odnalezieniem nie dalej niż kwantyl 50, 75, 90 i 95% (tak podaje
                    odcinki kalkulator: „połowa odnalezień do…, 9 na 10 do…”)

Niepewność: losowanie całych rzek ze zwracaniem (sprawy z jednej rzeki nie są niezależne).
"""
from __future__ import annotations

import math

import numpy as np

PROGI_KM = [0.0, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 128.0, math.inf]
PROGI_SKONCZONE = PROGI_KM[1:-1]
SIATKA = np.concatenate([[0.0], np.exp(np.linspace(math.log(0.005), math.log(4000.0), 900))])
POZIOMY = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
POZIOMY_STRATY = (0.05, 0.25, 0.50, 0.75, 0.95)
P_MIN = 1e-9   # najmniejsze prawdopodobieństwo przedziału w punktacji logarytmicznej (około 30 bitów)
# Sprawa otwarta: czasy bez odnalezienia [doby], dla których ocenia się prognozę „gdzie szukać”.
# To te same czasy, które podaje kalkulator na stronie.
OTWARTE_DOBY = (0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 14.0, 30.0, 60.0)
# Punkt odniesienia „bez modelu, ale ze znanym czasem”: dwa rozkłady empiryczne, dla spraw o sumie
# stopniodób (czas × temperatura wody) do tego progu i powyżej. Próg wybrany na sprawach uczących
# jako najsilniejszy z prostych kandydatów (PROTOKOL.md pkt 7).
PROG_ADD_ODNIESIENIA = 20.0   # °C·doba
MIN_W_GRUPIE_ODNIESIENIA = 5  # mniejsza grupa nie tworzy własnego rozkładu: zastępuje ją rozkład wszystkich spraw

_calka = getattr(np, "trapezoid", None) or np.trapz


def crps(f_siatka, obs):
    """CRPS z dystrybuanty podanej na SIATKA."""
    return float(_calka((np.asarray(f_siatka, dtype=float) - (SIATKA >= obs)) ** 2, SIATKA))


def numer_przedzialu(obs, lewostronnie_domkniete=False):
    """Numer przedziału odległości: domyślnie (a, b]; z `lewostronnie_domkniete` [a, b)."""
    strona = "right" if lewostronnie_domkniete else "left"
    return min(len(PROGI_KM) - 2, max(0, int(np.searchsorted(PROGI_KM, obs, side=strona)) - 1))


def punktacja_log(f_progi, obs, lewostronnie_domkniete=False):
    """f_progi: dystrybuanta w PROGI_SKONCZONE (10 liczb). Zwraca bity.

    Domyślnie f_progi = P(X ≤ próg) i przedziały (a, b]. Z `lewostronnie_domkniete` przedziały są [a, b),
    a f_progi musi być granicą lewostronną P(X < próg); oba warianty są wtedy wewnętrznie spójne.
    """
    fe = np.concatenate([[0.0], np.asarray(f_progi, dtype=float), [1.0]])
    b = numer_przedzialu(obs, lewostronnie_domkniete)
    return float(-math.log2(max(fe[b + 1] - fe[b], P_MIN)))


def strata_kwantylowa(kw, obs, poziom):
    """Strata kwantylowa (pinball) dla jednego poziomu."""
    d = obs - kw
    return float(max(poziom * d, (poziom - 1.0) * d))


def srednia_strata_kwantylowa(kwantyle, obs):
    """kwantyle: słownik poziom -> wartość; średnia po POZIOMY_STRATY."""
    return float(np.mean([strata_kwantylowa(kwantyle[q], obs, q) for q in POZIOMY_STRATY]))


def pit_z_siatki(f_siatka, obs):
    return float(np.interp(obs, SIATKA, np.asarray(f_siatka, dtype=float)))


def kwantyl_z_siatki(f_siatka, q):
    f = np.asarray(f_siatka, dtype=float)
    return float(SIATKA[min(len(SIATKA) - 1, int(np.searchsorted(f, q, side="left")))])


def dystrybuanta_empiryczna(xs, ws, punkty, lewostronna=False):
    """Ważona dystrybuanta empiryczna odległości, z domieszką 1/(n+1) rozkładu jednostajnego
    w skali logarytmicznej na zakresie siatki (żeby żaden przedział nie miał prawdopodobieństwa zero).

    Domyślnie P(X ≤ punkt); z `lewostronna` P(X < punkt)."""
    xs = np.asarray(xs, dtype=float)
    ws = np.asarray(ws, dtype=float)
    punkty = np.asarray(punkty, dtype=float)
    f = np.array([ws[(xs < g) if lewostronna else (xs <= g)].sum() for g in punkty]) / ws.sum()
    lo, hi = math.log(SIATKA[1]), math.log(SIATKA[-1])
    jedn = np.clip((np.log(np.maximum(punkty, SIATKA[1])) - lo) / (hi - lo), 0.0, 1.0)
    eps = 1.0 / (len(xs) + 1.0)
    return (1.0 - eps) * f + eps * jedn


def kwantyl_empiryczny(xs, ws, q):
    """Najmniejsze x, w którym `dystrybuanta_empiryczna` osiąga q. Liczone dokładnie, bez siatki:
    kwantyl leżący na skoku (np. dokładnie 0,5 km) jest równy tej wartości, a nie następnemu punktowi siatki."""
    xs = np.asarray(xs, dtype=float)
    ws = np.asarray(ws, dtype=float)
    kol = np.argsort(xs, kind="stable")
    v, c = xs[kol], np.cumsum(ws[kol]) / ws.sum()
    lo, hi = math.log(SIATKA[1]), math.log(SIATKA[-1])
    eps = 1.0 / (len(xs) + 1.0)
    jedn = lambda x: min(1.0, max(0.0, (math.log(max(x, SIATKA[1])) - lo) / (hi - lo)))  # noqa: E731
    z_jedn = lambda u: math.exp(lo + min(1.0, max(0.0, u)) * (hi - lo))                  # noqa: E731
    # odcinki stałej części schodkowej: [lewy, prawy) z wartością `schodek`
    lewe = [0.0] + [float(x) for x in v]
    schodki = [0.0] + [float(x) for x in c]
    for j, (lewy, schodek) in enumerate(zip(lewe, schodki)):
        if j + 1 < len(lewe) and lewe[j + 1] == lewy:
            continue                                  # kilka spraw w tym samym punkcie: liczy się ostatnia suma
        if j > 0 and (1.0 - eps) * schodek + eps * jedn(lewy) >= q:
            return lewy                               # q osiągnięte skokiem w tym punkcie
        prawy = next((x for x in lewe[j + 1:] if x > lewy), math.inf)
        if (1.0 - eps) * schodek + eps * jedn(prawy) >= q:
            return z_jedn((q - (1.0 - eps) * schodek) / eps)   # q osiągnięte między skokami, przez domieszkę
    return float(SIATKA[-1])


def odniesienie_empiryczne(xs, ws):
    """Rozkład odległości bez modelu w postaci potrzebnej punktacji:
    (dystrybuanta na siatce, w progach, kwantyle, granica lewostronna w progach)."""
    siatka = dystrybuanta_empiryczna(xs, ws, SIATKA)
    siatka[0] = 0.0
    progi = np.array(PROGI_SKONCZONE)
    return (siatka, dystrybuanta_empiryczna(xs, ws, progi), {q: kwantyl_empiryczny(xs, ws, q) for q in POZIOMY},
            dystrybuanta_empiryczna(xs, ws, progi, lewostronna=True))


def odniesienie_z_czasem(xs, ws, add, prog=PROG_ADD_ODNIESIENIA):
    """Punkt odniesienia znający czas. Zwraca słownik: czy suma stopniodób sprawy przekracza próg -> rozkład
    empiryczny odległości w tej grupie spraw (w postaci z `odniesienie_empiryczne`)."""
    xs, ws, add = (np.asarray(v, dtype=float) for v in (xs, ws, add))
    wszystkie = odniesienie_empiryczne(xs, ws)
    out = {}
    for powyzej in (False, True):
        m = (add > prog) if powyzej else (add <= prog)
        out[powyzej] = odniesienie_empiryczne(xs[m], ws[m]) if int(m.sum()) >= MIN_W_GRUPIE_ODNIESIENIA else wszystkie
    return out


def kwantyle_wazone(v, w, poziomy):
    """Kwantyle ważone (najmniejsza wartość, przy której skumulowana waga osiąga poziom)."""
    v, w = np.asarray(v, dtype=float), np.asarray(w, dtype=float)
    kol = np.argsort(v, kind="stable")
    c = np.cumsum(w[kol]) / w.sum()
    return [float(v[kol][min(len(v) - 1, int(np.searchsorted(c, p - 1e-12)))]) for p in poziomy]


def grupa_czasu(t, granice):
    """Numer grupy czasu: 0 dla t ≤ granice[0], 1 dla granice[0] < t ≤ granice[1] itd."""
    return int(np.searchsorted(np.asarray(granice, dtype=float), t, side="left"))


def wiersz_sprawy(obs, f_siatka, f_progi, kwantyle, f_progi_lewe=None):
    """Wszystkie miary jednej sprawy dla jednej prognozy rozkładowej.

    f_progi_lewe: granica lewostronna dystrybuanty w progach, do wariantu punktacji z przedziałami [a, b).
    Dla rozkładu ciągłego w progach jest równa f_progi (i tak przyjmuje się, gdy nie została podana)."""
    return {
        "crps": crps(f_siatka, obs),
        "logs": punktacja_log(f_progi, obs),
        "logs_lewe": punktacja_log(f_progi if f_progi_lewe is None else f_progi_lewe, obs, lewostronnie_domkniete=True),
        "pit": pit_z_siatki(f_siatka, obs),
        "strata_kw": srednia_strata_kwantylowa(kwantyle, obs),
        "blad_mediany": abs(kwantyle[0.50] - obs),
        "w50": bool(kwantyle[0.25] <= obs <= kwantyle[0.75]),
        "w80": bool(kwantyle[0.10] <= obs <= kwantyle[0.90]),
        "w90": bool(kwantyle[0.05] <= obs <= kwantyle[0.95]),
        "ponizej_q05": bool(obs < kwantyle[0.05]),
        "powyzej_q95": bool(obs > kwantyle[0.95]),
        "do_q50": bool(obs <= kwantyle[0.50]),
        "do_q75": bool(obs <= kwantyle[0.75]),
        "do_q90": bool(obs <= kwantyle[0.90]),
        "do_q95": bool(obs <= kwantyle[0.95]),
    }


def tablica(wiersze, pole):
    return np.array([float(w[pole]) for w in wiersze])


def streszczenie(wiersze, wagi):
    """Średnie ważone miar; pokrycia w procentach."""
    W = np.asarray(wagi, dtype=float)
    sr = lambda pole: float(np.average(tablica(wiersze, pole), weights=W))  # noqa: E731
    bm = tablica(wiersze, "blad_mediany")
    return {
        "n": len(wiersze),
        "suma_wag": round(float(W.sum()), 3),
        "crps_km": round(sr("crps"), 3),
        "punktacja_log_bit": round(sr("logs"), 3),
        "punktacja_log_lewe_bit": round(sr("logs_lewe"), 3),
        "strata_kwantylowa_km": round(sr("strata_kw"), 3),
        "mae_mediany_km": round(sr("blad_mediany"), 2),
        "medae_mediany_km": round(mediana_wazona(bm, W), 2),
        "pokrycie_50": round(100 * sr("w50"), 1),
        "pokrycie_80": round(100 * sr("w80"), 1),
        "pokrycie_90": round(100 * sr("w90"), 1),
        "ponizej_q05_proc": round(100 * sr("ponizej_q05"), 1),
        "powyzej_q95_proc": round(100 * sr("powyzej_q95"), 1),
        "do_q50_proc": round(100 * sr("do_q50"), 1),
        "do_q75_proc": round(100 * sr("do_q75"), 1),
        "do_q90_proc": round(100 * sr("do_q90"), 1),
        "do_q95_proc": round(100 * sr("do_q95"), 1),
        "pit_decyle": np.histogram(tablica(wiersze, "pit"), bins=np.linspace(0, 1, 11))[0].tolist(),
        "spraw_na_dnie_punktacji_log": int(np.sum(tablica(wiersze, "logs") >= -math.log2(P_MIN) - 1e-9)),
    }


def mediana_wazona(v, w):
    v, w = np.asarray(v, dtype=float), np.asarray(w, dtype=float)
    kol = np.argsort(v)
    c = np.cumsum(w[kol])
    return float(v[kol][int(np.searchsorted(c, 0.5 * c[-1]))])


def losowania_rzek(rzeki, ile, ziarno):
    """Indeksy spraw w kolejnych losowaniach całych rzek ze zwracaniem."""
    rzeki = np.asarray(rzeki)
    nazwy = sorted(set(rzeki.tolist()))
    idx = {r: np.where(rzeki == r)[0] for r in nazwy}
    rng = np.random.default_rng(ziarno)
    for _ in range(ile):
        yield np.concatenate([idx[r] for r in rng.choice(nazwy, len(nazwy))])


def przedzialy_rzekami(wartosci, wagi, rzeki, ile=10000, ziarno=20261224):
    """95% przedziały średnich ważonych. `wartosci`: słownik nazwa -> tablica po sprawach."""
    W = np.asarray(wagi, dtype=float)
    nazwy = list(wartosci)
    M = np.column_stack([np.asarray(wartosci[k], dtype=float) for k in nazwy])
    proby = np.empty((ile, len(nazwy)))
    for b, idx in enumerate(losowania_rzek(rzeki, ile, ziarno)):
        w = W[idx]
        proby[b] = (M[idx] * w[:, None]).sum(axis=0) / w.sum()
    lo, hi = np.percentile(proby, [2.5, 97.5], axis=0)
    return {k: [float(lo[i]), float(hi[i])] for i, k in enumerate(nazwy)}
