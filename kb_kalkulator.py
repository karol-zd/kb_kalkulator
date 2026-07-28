import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import io
from typing import Optional
import requests


st.set_page_config(
    layout="wide",
    page_title="Kalkulator Opłacalności Formy Opodatkowania",
    page_icon="📈",
    initial_sidebar_state='expanded'
)
if not st.experimental_user.get("is_logged_in"):
    if st.button("Zaloguj się"):
        st.login("google")

is_logged_in = st.experimental_user.get("is_logged_in")

def is_valid_image(url):
    try:
        response = requests.get(url, timeout=3)
        return response.status_code == 200 and 'image' in response.headers['Content-Type']
    except:
        return False

if is_logged_in == True and st.experimental_user.get("email_verified"):
    with st.sidebar:
        user_picture = st.experimental_user.picture
        fallback_image = "kb_logo_tsp.png" 

        # Choose avatar based on availability
        avatar = user_picture if is_valid_image(user_picture) else fallback_image

        st.image(avatar, width=100)
        st.text(f"{st.experimental_user.name}")
        if st.button("Logout"):
            st.logout()

emails_list = [
    "zdankowski.karol@gmail.com",
    'b.cogiel@kbdoradztwo.pl',
    'z.urbanowicz@kancelaria-klb.pl',
    'k.maruszak@kancelaria-klb.pl',
    'j.kalus@kancelaria-klb.pl',
    'a.wszolek@kancelaria-klb.pl',
    'wojciech7951@gmail.com'
]



# ==============================
#           FUNKCJE
# ==============================

def oblicz_podatek_skala(dochod, ulgi=0, wspolne=False):
    """
    Skala podatkowa:
    - 0% do 30 tys. zł
    - 12% powyżej 30 tys. do 120 tys. zł (minus 3600 zł)
    - 32% powyżej 120 tys. zł (dodajemy 10800 zł)
    UWAGA: wspolne=True oznacza rozliczenie wspólne tylko dla skali.
    """
    if wspolne:
        dochod = dochod / 2.0

    if dochod <= 30000:
        podatek = 0
    elif dochod <= 120000:
        podatek = dochod * 0.12 - 3600
    else:
        podatek = (dochod - 120000) * 0.32 + 10800

    podatek = max(podatek - ulgi, 0)
    if wspolne:
        return podatek * 2
    return podatek


def oblicz_podatek_liniowy(dochod, ulgi=0):
    """
    Podatek liniowy 19%. 
    Wspólne rozliczenie nie jest dostępne w tej formie – usunięto param. wspolne.
    """
    if dochod < 0:
        dochod = 0
    podatek = dochod * 0.19
    podatek = max(podatek - ulgi, 0)
    return podatek


def oblicz_ryczalt(przychody_czesciowe, ulgi=0):
    """
    Ryczałt od przychodów:
    - Liste krotek (kwota, stawka)
    - sumujemy kwota_i * stawka_i
    - wspólne rozliczenie nie ma zastosowania przy ryczałcie (usunięto).
    """
    podatek = 0
    for (kwota, stawka) in przychody_czesciowe:
        podatek += kwota * stawka
    podatek = max(podatek - ulgi, 0)
    return podatek


def oblicz_cit_klasyczny(dochod_spolki, maly_podatnik_spolka=False, dodatkowe_koszty=0):
    """
    CIT klasyczny: 9% (mały podatnik) lub 19%.
    """
    if dochod_spolki < 0:
        return 0
    dochod_opodatk = dochod_spolki - dodatkowe_koszty
    if dochod_opodatk < 0:
        dochod_opodatk = 0
    stawka = 0.09 if maly_podatnik_spolka else 0.19
    return dochod_opodatk * stawka


def oblicz_cit_estonski(dochod_spolki, maly_podatnik_spolka=False, dodatkowe_koszty=0, przewidywana_wyplata=0):
    """
    CIT estoński (uproszczenie).
    Jeśli brak wypłaty, brak podatku estońskiego.
    """
    if dochod_spolki < 0:
        return 0, "Dochód ujemny, brak CIT estońskiego."
    dochod = dochod_spolki - dodatkowe_koszty
    if dochod < 0:
        dochod = 0
    if przewidywana_wyplata == 0:
        return 0, "Brak przewidywanej wypłaty. CIT estoński nie jest naliczany."
    if maly_podatnik_spolka:
        return dochod * 0.10, "Estoński CIT (mały podatnik = 10%)"
    else:
        return dochod * 0.20, "Estoński CIT (duży podatnik = 20%)"


def oblicz_dywidenda_estonska(zysk_wyplacany, cit_zaplacony, maly_podatnik_spolka=False):
    """
    Mechanizm pomniejszenia PIT od dywidendy o 70% lub 90% zapłaconego CIT estońskiego.
    PIT nominalnie 19%.
    """
    if zysk_wyplacany <= 0:
        return 0
    podatek_nominalny = zysk_wyplacany * 0.19

    if maly_podatnik_spolka:
        odliczenie = 0.90 * cit_zaplacony
    else:
        odliczenie = 0.70 * cit_zaplacony

    return max(0, podatek_nominalny - odliczenie)


def oblicz_dywidenda_estonska_szczegolowa(zysk_wspolnika, cit_zaplacony, udzial_procent, maly_podatnik_spolka=False):
    """
    Oblicza PIT od dywidendy w CIT estoński dla jednego wspólnika wg wzoru:
      PIT_nominal = kwota_dywidendy * 0.19
      Odliczenie = factor * ((udział_procent/100) * CIT_zaplacony)
      PIT_final = PIT_nominal - Odliczenie, nie mniejsze niż 0.
      
    Przykład dla małego podatnika:
      - Dywidenda: 50 000 zł → 50 000 * 0.19 = 9 500 zł PIT nominalnie
      - CIT estoński: 100 000 zł * 10% = 10 000 zł
      - Udział wspólnika: 50% → CIT przypadający: 10 000 * 0.5 = 5 000 zł
      - Mechanizm odliczenia (90%): 0.90 * 5 000 zł = 4 500 zł
      - Ostateczny PIT: 9 500 - 4 500 = 5 000 zł
    """
    if zysk_wspolnika <= 0:
        return 0
    pit_nominal = zysk_wspolnika * 0.19
    factor = 0.90 if maly_podatnik_spolka else 0.70
    odliczenie = factor * ((udzial_procent / 100) * cit_zaplacony)
    pit_final = pit_nominal - odliczenie
    return pit_final if pit_final > 0 else 0



def oblicz_podatek_od_wyplaty(rodzaj_wyplaty, zysk_wyplacany, maly_podatnik_spolka, cit_estonski=False):
    """
    Zwraca (rodzaj, [stawki_podatku], ewentualna_dodatkowa_stawka_zdrowotna).
    Multi-wypłaty będą obsługiwane w pętli.
    """
    if rodzaj_wyplaty == "Faktura JDG":
        # Do 120k → 12%, powyżej 120k → 19% (uproszczenie)
        if zysk_wyplacany <= 120000:
            return "faktura_jdg", [0.12], None
        else:
            return "faktura_jdg", [0.19], None

    if rodzaj_wyplaty == "świadczenia właścicielskie":
        return "skala", [0.12, 0.32], None

    elif rodzaj_wyplaty == "powołanie do zarządu":
        # Skala + 9% składka? (uproszczenie)
        return "skala", [0.12, 0.32], 0.09

    elif rodzaj_wyplaty == "umowa o pracę":
        # Skala + 9% składka? (uproszczenie)
        return "skala", [0.12, 0.32], 0.09

    elif rodzaj_wyplaty == "najem prywatny":
        # Ryczałt [8.5, 12.5]
        return "ryczalt", [0.085, 0.125], None

    elif rodzaj_wyplaty == "dywidenda":
        if cit_estonski:
            # osobno liczymy oblicz_dywidenda_estonska
            return "estoński CIT", [0], None
        else:
            # Dywidenda = 19% PIT
            return "dywidenda", [0.19], None

    else:
        # "inna forma (10%)"
        return "inne", [0.10], None


def oblicz_zus(
    typ_zusu: str,
    dochod: Optional[float] = None,
    forma_opodatkowania: Optional[str] = None
):
    """
    Wylicza składki roczne ZUS.
    ### ZMIANA WG FEEDBACKU ###
    Usuwamy minimalną składkę zdrowotną 3779,52 zł, bo doradca wskazywał 
    że dotychczasowe wartości mogły generować nieścisłości.
    """
    # Stałe składki społeczne (rocznie)
    if typ_zusu == "standardowy":
        skladka_spoleczna = 21287.52
    elif typ_zusu == "preferencyjny":
        skladka_spoleczna = 8080.64
    elif typ_zusu == "maly_zus_plus":
        skladka_spoleczna = 14000  # uproszczenie
    elif typ_zusu == "zerowy":
        skladka_spoleczna = 0
    elif typ_zusu == "ulga_na_start":
        skladka_spoleczna = 0
    else:
        raise ValueError("Nieznany typ ZUS")

    skladka_zdrowotna = 0
    if forma_opodatkowania in ["skala", "liniowy", "ryczałt"]:
        if not dochod or dochod < 0:
            dochod = 0
        # Składka zdrowotna zależna od formy
        if forma_opodatkowania == "skala":
            skladka_zdrowotna = dochod * 0.09
        elif forma_opodatkowania == "liniowy":
            skladka_zdrowotna = dochod * 0.049
        elif forma_opodatkowania == "ryczałt":
            if dochod <= 60000:
                skladka_zdrowotna = 5033.52
            elif dochod <= 300000:
                skladka_zdrowotna = 8389.20
            else:
                skladka_zdrowotna = 15101.28
        # W TEJ WERSJI USUWAMY MINIMUM: 
        # if skladka_zdrowotna < 3779.52:
        #     skladka_zdrowotna = 3779.52

    return {
        "koszt_zus": round(skladka_spoleczna, 2),
        "skladka_zdrowotna": round(skladka_zdrowotna, 2),
        "calosc": round(skladka_spoleczna + skladka_zdrowotna, 2)
    }


def main():
    # === DOMYŚLNE WARTOŚCI ZMIENNYCH (zabezpieczenie przed UnboundLocalError) ===
    zysk_na_reke = 0.0
    cit_kom = 0.0
    dochod_kom = 0.0
    total_pit_od_wyplat = 0.0
    cit_klasyczny_val = 0.0
    zysk_spolki_netto = 0.0
    minimalna_skladka_zdrowotna = 0.0
    pit_skala = 0.0
    pit_lin = 0.0
    pit_ryczalt = 0.0
    dochod_jdg_po_ksieg = 0.0
    dochod_spolki_pit = 0.0
    dochod_spolki_cit = 0.0

    st.title("Kalkulator Opłacalności Formy Opodatkowania")
    # bez logowania przez google na czas testów, potem wystarczy uruchomić kod poniżej a ten jeszcze niżej usunąć
    # if is_logged_in == True and st.experimental_user.get("email_verified") and st.experimental_user.get("email") in emails_list:
    if is_logged_in ==True or False:
    # ------------------------------
    #   PRZYCHODY, KOSZTY
    #   ZMIANA WG FEEDBACKU #1:
    #   Zamiast sliderów -> number_input
    # ------------------------------
        st.subheader("Przychody i Koszty (roczne)")

        przychody = st.number_input(
            "Przewidywane roczne przychody (zł)",
            min_value=0,
            max_value=100000000,
            step=1000,
            value=100000
        )
        koszty = st.number_input(
            "Przewidywane roczne koszty (zł)",
            min_value=0,
            max_value=100000000,
            step=1000,
            value=50000
        )

        dochod = max(przychody - koszty, 0)

        st.info(f"Przychody roczne: {przychody} zł")
        st.info(f"Koszty roczne: {koszty} zł")
        st.info(f"Dochód (brutto): {dochod} zł")

        # Koszty księgowości
        # ZMIANA WG FEEDBACKU #2:
        # Ustalamy step=100 lub dajemy wolne wpisy.
        st.subheader("Koszty księgowości (zł/rok)")
        koszt_ksieg_jdg = st.number_input(
            "Koszt księgowości JDG (zł/rok)",
            min_value=0.0,
            step=100.0,
            value=2400.0
        )
        koszt_ksieg_spolka = st.number_input(
            "Koszt księgowości spółki (zł/rok)",
            min_value=0.0,
            step=100.0,
            value=4800.0
        )

        zysk_po_ksieg_jdg = max(przychody - koszty - koszt_ksieg_jdg, 0)
        st.success(f"Zysk po księgowości JDG: {zysk_po_ksieg_jdg} zł")


        zysk_po_ksieg_spolka = max(przychody - koszty - koszt_ksieg_spolka, 0)
        st.success(f"Zysk po księgowości spółki: {zysk_po_ksieg_spolka} zł")

        zysk_po_księg_estocit = max(przychody - koszty - 2 * koszt_ksieg_spolka, 0)
        st.success(f"Zysk po księgowości spółki na cicie estońskim: {zysk_po_księg_estocit} zł")


        typ_zusu = st.selectbox(
            "Wybierz rodzaj ZUS:",
            ["standardowy", "ulga_na_start", "preferencyjny", "maly_zus_plus", "zerowy"]
        )

        # ------------------------------
        #   WYBÓR FORM OPODATKOWANIA (JDG)
        # ------------------------------
        st.header("Formy opodatkowania JDG")

        # ZMIANA: wspólne rozliczenie ma sens tylko przy skali
        # Nie ma przy liniowym i ryczałcie
        formy_jdg = st.multiselect(
            "Wybierz formy opodatkowania JDG:",
            ["Skala podatkowa", "Podatek liniowy", "Ryczałt"]
        )

        # Dodatkowy input do ewentualnego ryczałtu – stawki
        st.subheader("Ryczałt (JDG) - różne stawki")
        liczba_linii_ryczalt_jdg = st.number_input(
            "Ile rodzajów przychodów (z różnymi stawkami)?",
            value=1,
            min_value=1
        )

        ryczalt_data_jdg = []
        for i in range(int(liczba_linii_ryczalt_jdg)):
            col1, col2 = st.columns(2)
            with col1:
                kwota_ = st.number_input(
                    f"Przychód (JDG) dla stawki {i+1} (zł)",
                    value=float(przychody if i == 0 else 0),
                    step=1000.0,
                    key=f"rycz_kwota_jdg_{i}"
                )
            with col2:
                procentowa_stawka_ = st.number_input(
                    f"Stawka ryczałtu (JDG) {i+1} (w %)",
                    value=8.5,
                    min_value=0.0,
                    max_value=100.0,
                    step=0.1,
                    key=f"rycz_stawka_jdg_{i}"
                )
            stawka_ = procentowa_stawka_ / 100
            ryczalt_data_jdg.append((kwota_, stawka_))

        # ZMIANA WG FEEDBACKU #6:
        # Sprawdzamy, czy suma wpisanych przychodów ryczałtowych == przychody (lub się zbliża).
        # Możemy ewentualnie ostrzegać:
        suma_ryczalt = sum(k[0] for k in ryczalt_data_jdg)
        if "Ryczałt" in formy_jdg:
            if abs(suma_ryczalt - przychody) > 1e-6:
                st.warning(
                    "Suma przychodów w poszczególnych stawkach ryczałtu "
                    f"({suma_ryczalt:.2f} zł) nie pokrywa się z całkowitymi przychodami "
                    f"({przychody:.2f} zł)."
                )

        # ------------------------------
        #   WYBÓR SPÓŁEK PIT
        # ------------------------------
        st.header("Spółki PIT (np. cywilna, jawna)")

        spolki_pit = st.multiselect(
            "Wybierz spółki PIT do porównania:",
            ["Spółka Cywilna (PIT)", "Spółka Jawna (PIT)"]
        )

        # ------------------------------
        #   WYBÓR SPÓŁEK CIT
        # ------------------------------
        st.header("Spółki CIT (z o.o., komandytowa)")

        spolki_cit = st.multiselect(
            "Wybierz spółki CIT do porównania:",
            ["Spółka z o.o. (CIT)", "Spółka Komandytowa (CIT)"]
        )

        st.subheader("Wspólnicy w spółce (łączny % = 100)")
        liczba_wspolnikow = st.number_input(
            "Liczba wspólników",
            value=2,
            min_value=1
        )
        udzialy_text = st.text_input(
            "Udziały wspólników w % (rozdzielone przecinkami)",
            value="50,50"
        )

        # Dla spółek PIT – wybór formy
        st.subheader("Formy opodatkowania spółek PIT (jeśli wybrano)")
        formy_pit_spolek = {}
        for sp in spolki_pit:
            forma = st.selectbox(
                f"Forma opodatkowania dla {sp}",
                ["skala", "liniowy", "ryczałt"],  # niby można
                key=f"form_opodatk_{sp}"
            )
            formy_pit_spolek[sp] = forma

        ryczalt_dla_pit = st.number_input(
            "Stawka ryczałtu (dla spółki PIT w %, jeśli wybrano ryczałt)",
            value=8.5,
            min_value=0.0,
            max_value=100.0,
            step=0.1
        )

        # CIT estoński
        st.subheader("CIT Estoński")
        cit_estonski = st.checkbox("Zastosuj CIT estoński dla spółek CIT")

        # Mały czy duży podatnik
        st.subheader("Mały podatnik?")
        maly_podatnik_spolka = st.checkbox("Zaznacz, jeśli spółka jest małym podatnikiem")

        # ZMIANA WG FEEDBACKU #3 i #4:
        # Rodzaje wypłat ze spółki z o.o. - MULTISELECT
        # Przewidywana wysokość - roczna czy miesięczna
        st.subheader("Rodzaje wypłat ze spółek CIT")
        rodzaje_wyplat = st.multiselect(
            "Wybierz rodzaje wypłat",
            [
                "dywidenda",
                "powołanie do zarządu",
                "umowa o pracę",
                "najem prywatny",
                "świadczenia właścicielskie",
                "inna forma (10%)",
                "Faktura JDG"
            ]
        )

        st.subheader("Okres wypłaty")
        czy_miesieczna = st.radio("Czy kwota wypłaty będzie miesięczna czy roczna?", ("roczna", "miesięczna"))

        wyplaty_dict = {}
        for r in rodzaje_wyplat:
            kwota = st.number_input(
                f"Przewidywana kwota wypłaty ({r}) [zł]",
                min_value=0.0,
                step=1000.0,
                value=0.0,
                key=f"wyplata_{r}"
            )
            # jeśli użytkownik wybierze miesięczna → mnożymy ×12
            if czy_miesieczna == "miesięczna":
                kwota = kwota * 12
            wyplaty_dict[r] = kwota

        # ------------------------------
        #   OPCJE DODATKOWE
        # ------------------------------
        st.subheader("Opcje dodatkowe (tylko dla skali podatkowej)")
        wspolne_rozliczenie = st.checkbox("Rozliczenie wspólne z niepracującym małżonkiem (tylko skala PIT)", value=False)

        ulgi_podatkowe = st.number_input(
            "Kwota ulg podatkowych (zł)",
            value=0.0,
            min_value=0.0,
            step=100.0
        )

        # PRZYCISK OBLICZ
        if st.button("Oblicz"):
            st.write("## Wyniki")

            # Parsowanie udziałów
            try:
                udzialy_list = [float(x.strip()) for x in udzialy_text.split(",")]
            except:
                st.error("Błędny format udziałów. Podaj procenty rozdzielone przecinkami.")
                udzialy_list = [100.0 / float(liczba_wspolnikow)] * int(liczba_wspolnikow)

            sm = sum(udzialy_list)
            if abs(sm - 100) > 0.01:
                st.warning("Suma udziałów nie równa się 100%. Proporcjonalnie skaluję do 100%.")
                udzialy_list = [u / sm * 100 for u in udzialy_list]

            # ------------------------------------
            # 1. Porównanie JDG
            # ------------------------------------
            st.write("### 1. Porównanie JDG")

            formy_jdg_list = []
            podatki_jdg_list = []
            dochod_netto_jdg_list = []

            dochod_jdg_po_ksieg = dochod - koszt_ksieg_jdg
            if dochod_jdg_po_ksieg < 0:
                dochod_jdg_po_ksieg = 0

            # SKALA
            
            if "Skala podatkowa" in formy_jdg:
                pit_skala = oblicz_podatek_skala(
                    dochod_jdg_po_ksieg,
                    ulgi_podatkowe if wspolne_rozliczenie else 0,
                    wspolne=wspolne_rozliczenie
                )
                netto = dochod_jdg_po_ksieg - pit_skala
                # ZUS
                zus_res = oblicz_zus(typ_zusu, dochod_jdg_po_ksieg, forma_opodatkowania="skala")
                net_after_zus = netto - zus_res["calosc"]
                if net_after_zus < 0: 
                    net_after_zus = 0

                formy_jdg_list.append("JDG - Skala")
                podatki_jdg_list.append(pit_skala)
                dochod_netto_jdg_list.append(net_after_zus)

            # Liniowy
            if "Podatek liniowy" in formy_jdg:
                pit_lin = oblicz_podatek_liniowy(dochod_jdg_po_ksieg, ulgi_podatkowe)
                netto = dochod_jdg_po_ksieg - pit_lin
                # ZUS
                zus_res = oblicz_zus(typ_zusu, dochod_jdg_po_ksieg, forma_opodatkowania="liniowy")
                net_after_zus = netto - zus_res["calosc"]
                if net_after_zus < 0:
                    net_after_zus = 0

                formy_jdg_list.append("JDG - Liniowy")
                podatki_jdg_list.append(pit_lin)
                dochod_netto_jdg_list.append(net_after_zus)

            # Ryczałt
            if "Ryczałt" in formy_jdg:
                pit_ryczalt = oblicz_ryczalt(ryczalt_data_jdg, ulgi_podatkowe)
                netto = dochod_jdg_po_ksieg - pit_ryczalt
                if netto < 0:
                    netto = 0
                # ZUS
                zus_res = oblicz_zus(typ_zusu, dochod_jdg_po_ksieg, forma_opodatkowania="ryczałt")
                net_after_zus = netto - zus_res["calosc"]
                if net_after_zus < 0:
                    net_after_zus = 0

                formy_jdg_list.append("JDG - Ryczałt")
                podatki_jdg_list.append(pit_ryczalt)
                dochod_netto_jdg_list.append(net_after_zus)

            if len(formy_jdg_list) > 0:
                df_jdg = pd.DataFrame({
                    "Forma": formy_jdg_list,
                    "Podatek PIT (zł)": podatki_jdg_list,
                    "Dochód netto (po PIT i ZUS)": dochod_netto_jdg_list
                })
                st.dataframe(df_jdg, use_container_width=True)
            else:
                df_jdg = pd.DataFrame()
                st.info("Nie wybrano form opodatkowania dla JDG")

            # ------------------------------------
            # 2. Spółki PIT
            # ------------------------------------
            st.write("### 2. Spółki PIT")

            all_sp_pit_tables = {}
            dochod_spolki_pit = przychody - koszty - koszt_ksieg_spolka
            if dochod_spolki_pit < 0:
                dochod_spolki_pit = 0

            for sp in spolki_pit:
                forma_opod = formy_pit_spolek[sp]
                st.write(f"#### {sp} - forma: {forma_opod}")

                data_rows = []
                pit_sum = 0

                if forma_opod == "ryczałt":
                    zus_pit = oblicz_zus(typ_zusu, zysk_po_ksieg_spolka, forma_opodatkowania="ryczałt")
                    stawka = ryczalt_dla_pit / 100
                    pit_spolki_rycz = dochod_spolki_pit * stawka - ulgi_podatkowe
                    pit_spolki_rycz = max(pit_spolki_rycz, 0)
                    pit_sum = pit_spolki_rycz
                    for i, udz in enumerate(udzialy_list):
                        pit_wsp = (dochod_spolki_pit * (udz / 100)) * stawka - (ulgi_podatkowe / liczba_wspolnikow)
                        pit_wsp = max(pit_wsp, 0)
                        data_rows.append({
                            "Wspólnik": f"Wspólnik {i+1} ({udz:.1f}%)",
                            "Podatek PIT (zł)": round(pit_wsp, 2)
                        })
                elif forma_opod == "skala":
                    zus_pit = oblicz_zus(typ_zusu, zysk_po_ksieg_spolka, forma_opodatkowania="skala")
                    # Skala PIT, ewentualnie wspolne_rozliczenie?
                    # Dla spółek PIT przy wspólnikach raczej każdy rozlicza się osobno.
                    # Kod tu liczy prosto:
                    for i, udz in enumerate(udzialy_list):
                        czesc_wsp = dochod_spolki_pit * (udz / 100)
                        pit_wsp = oblicz_podatek_skala(czesc_wsp, ulgi_podatkowe / liczba_wspolnikow, False)
                        pit_sum += pit_wsp
                        data_rows.append({
                            "Wspólnik": f"Wspólnik {i+1} ({udz:.1f}%)",
                            "Podatek PIT (zł)": round(pit_wsp, 2)
                        })
                elif forma_opod == "liniowy":
                    zus_pit = oblicz_zus(typ_zusu, zysk_po_ksieg_spolka, forma_opodatkowania="liniowy")
                    # Podatek 19%
                    for i, udz in enumerate(udzialy_list):
                        czesc_wsp = dochod_spolki_pit * (udz / 100)
                        pit_wsp = oblicz_podatek_liniowy(czesc_wsp, ulgi_podatkowe / liczba_wspolnikow)
                        pit_sum += pit_wsp
                        data_rows.append({
                            "Wspólnik": f"Wspólnik {i+1} ({udz:.1f}%)",
                            "Podatek PIT (zł)": round(pit_wsp, 2)
                        })
                else:
                    pass

                zysk_netto_spolki = dochod_spolki_pit - pit_sum
                if zysk_netto_spolki < 0:
                    zysk_netto_spolki = 0
                data_rows.append({
                    "Wspólnik": "Zysk NETTO spółki (po PIT)",
                    "Podatek PIT (zł)": round(zysk_netto_spolki, 2)
                })

                df_sp_pit = pd.DataFrame(data_rows)
                st.dataframe(df_sp_pit, use_container_width=True)
                all_sp_pit_tables[sp] = df_sp_pit

            # ------------------------------------
            # 3. Spółki CIT
            # ------------------------------------
            st.write("### 3. Spółki CIT")

            zoo_rows = []
            df_zoo = pd.DataFrame()  # sp. z o.o.
            df_komandytowa = pd.DataFrame()  # sp. komandyt.
            
            print(udzialy_list)
            # 3a) Spółka z o.o.
            if "Spółka z o.o. (CIT)" in spolki_cit:
                # Suma wypłat
                suma_wyplat = sum(wyplaty_dict.values())
                

                # Dla CIT klasycznego od dochodu odejmujemy
                # jedynie te wypłaty, które są KOSZTEM SPÓŁKI
                # Według uproszczeń w kodzie: 
                # - powołanie do zarządu / umowa o pracę => tak (koszt)
                # - dywidenda => nie
                # - najem prywatny => to zależy, w uproszczeniu pomijamy
                # itp.




                koszty_wyplat = 0
                for rodz in rodzaje_wyplat:
                    if rodz in ["powołanie do zarządu", "umowa o pracę"]:
                        koszty_wyplat += wyplaty_dict[rodz]
                    # reszta w uproszczeniu nie pomniejsza CIT

                dochod_spolki_cit = (przychody - koszty - koszt_ksieg_spolka) - koszty_wyplat
                if dochod_spolki_cit < 0:
                    dochod_spolki_cit = 0

                if cit_estonski:
                    dochod_spolki_cit = (przychody - koszty - 2* koszt_ksieg_spolka) - koszty_wyplat
                    # CIT Estoński
                    cit_zaplacony, info_esto = oblicz_cit_estonski(
                        dochod_spolki_cit,
                        maly_podatnik_spolka,
                        0,  # inne koszty -> już ujęte
                        suma_wyplat
                    )
                    zysk_po_cit = dochod_spolki_cit - cit_zaplacony
                    if zysk_po_cit < 0:
                        zysk_po_cit = 0

                    # PIT od wypłat
                    total_pit_od_wyplat = 0
                    for rodz, kwota_wyp in wyplaty_dict.items():
                        # Tylko dywidenda ma oblicz_dywidenda_estonska
                        if rodz == "dywidenda":
                            # Dla każdej wypłaty dywidendy obliczamy podatek dla każdego wspólnika osobno
                            for i, udzial in enumerate(udzialy_list):
                                # Obliczamy część dywidendy przypadającą na danego wspólnika
                                dywidenda_wspolnika = kwota_wyp
                                pit_dyw = oblicz_dywidenda_estonska_szczegolowa(
                                    dywidenda_wspolnika,      # kwota dywidendy dla wspólnika
                                    cit_zaplacony,            # całkowity CIT zapłacony przez spółkę
                                    udzial,             # udział wspólnika jako ułamek (np. 50% → 0.5)
                                    maly_podatnik_spolka
                                )
                                total_pit_od_wyplat += pit_dyw
                                
                        else:
                            # W estońskim CIT, wg uproszczenia,
                            # reszta opodatkowana 19% (kod tak przyjął).
                            total_pit_od_wyplat += kwota_wyp * 0.19

                    podatki_lacznie = cit_zaplacony + total_pit_od_wyplat
                    zysk_netto_spolki = zysk_po_cit  # co w spółce zostaje
                    # zysk wspólników =  (suma wypłat) - (pit od tych wypłat)
                    zysk_wspolnicy_na_reke = suma_wyplat - total_pit_od_wyplat
                    if zysk_wspolnicy_na_reke < 0:
                        zysk_wspolnicy_na_reke = 0

                    zoo_rows.append({
                        "Spółka": "Spółka z o.o. (estoński CIT)",
                        "podatek CIT": round(cit_zaplacony, 2),
                        "podatek od wypłat (PIT)": round(total_pit_od_wyplat, 2),
                        "podatki łącznie": round(podatki_lacznie, 2),
                        "zysk spółki po CIT": round(zysk_netto_spolki, 2),
                        "zysk na rękę wspólników": round(zysk_wspolnicy_na_reke, 2)
                    })

                    
                    # CIT klasyczny____________________________________________________________________________________________________________
                    cit_klasyczny_val = oblicz_cit_klasyczny(
                        dochod_spolki_cit + koszt_ksieg_spolka ,   #w cicie jest inny dochod spolki wiec tak musiałem dodać aby sie zniwelowało
                        maly_podatnik_spolka,
                        0
                    )
                    zysk_po_cit = dochod_spolki_cit - cit_klasyczny_val + koszt_ksieg_spolka
                    if zysk_po_cit < 0:
                        zysk_po_cit = 0

            
                    # PIT od wypłat
                    total_pit_od_wyplat = 0

                    # Sumujemy wypłaty typu "skala" oraz zbieramy pozostałe wypłaty do dalszego przetwarzania
                    suma_skala = 0
                    stawki_skala = None
                    skladka_skala = None
                    debug_info = []

                    inne_wyplaty = []  # lista wypłat innych niż "skala"

                    for rodz, kwota_wyp in wyplaty_dict.items():
                        typ, stawki, skladka = oblicz_podatek_od_wyplaty(rodz, kwota_wyp, maly_podatnik_spolka, cit_estonski=False)
                        if typ == "skala":
                            suma_skala += kwota_wyp
                            stawki_skala = stawki  # zakładamy, że dla wypłat "skala" stawki są identyczne
                            skladka_skala = skladka
                            debug_info.append(f"Wypłata '{rodz}': kwota = {kwota_wyp} zł, stawki = {stawki}, składka = {skladka}")
                        else:
                            # Zapisujemy wypłaty inne niż "skala" do dalszego przetwarzania
                            inne_wyplaty.append((rodz, kwota_wyp, stawki, skladka))

                    st.write("[DEBUG] Szczegóły wypłat typu 'skala':", debug_info)
                    st.write(f"[DEBUG] Łączna suma wypłat typu 'skala': {suma_skala} zł")

                    # Obliczamy PIT dla łącznej kwoty wypłat "skala"
                    if stawki_skala is not None:
                        if suma_skala <= 120000:
                            spit_skala = suma_skala * stawki_skala[0]
                        else:
                            spit_skala = 120000 * stawki_skala[0] + (suma_skala - 120000) * stawki_skala[1]
                        if skladka_skala:
                            spit_skala += suma_skala * skladka_skala
                        st.write(f"[DEBUG] Obliczony PIT wg skali dla łącznej kwoty {suma_skala} zł wynosi: {spit_skala} zł")
                    else:
                        spit_skala = 0

                    total_pit_od_wyplat += spit_skala

                    # Przetwarzamy pozostałe typy wypłat (np. "ryczalt", "dywidenda", "faktura_jdg" itd.)
                    for rodz, kwota_wyp, stawki, skladka in inne_wyplaty:
                        pit_local = 0
                        if rodz == "ryczalt":
                            if kwota_wyp <= 100000:
                                pit_local = kwota_wyp * stawki[0]
                            else:
                                pit_local = 100000 * stawki[0] + (kwota_wyp - 100000) * stawki[1]
                        elif rodz == "dywidenda":
                            # Najpierw obliczamy kwotę zwolnienia (50% kwoty, maksymalnie 60k)
                            base = kwota_wyp
                            possible_exempt = 0.5 * base
                            if possible_exempt > 60000:
                                possible_exempt = 60000
                            taxable = base - possible_exempt
                            if taxable < 0:
                                taxable = 0
                            pit_local = taxable * 0.19
                        elif rodz == "faktura_jdg":
                            pit_local = kwota_wyp * stawki[0]
                        else:
                            pit_local = kwota_wyp * stawki[0]

                        total_pit_od_wyplat += pit_local


                        total_pit_od_wyplat += pit_local

                    podatki_lacznie = cit_klasyczny_val + total_pit_od_wyplat
                    zysk_netto_spolki = zysk_po_cit
                    if zysk_netto_spolki < 0:
                        zysk_netto_spolki = 0
                    zysk_wspolnicy_na_reke = suma_wyplat - total_pit_od_wyplat
                    if zysk_wspolnicy_na_reke < 0:
                        zysk_wspolnicy_na_reke = 0

                    zoo_rows.append({
                        "Spółka": "Spółka z o.o. (klasyczny CIT)",
                        "podatek CIT": round(cit_klasyczny_val, 2),
                        "podatek od wypłat (PIT)": round(total_pit_od_wyplat, 2),
                        "podatki łącznie": round(podatki_lacznie, 2),
                        "zysk spółki po CIT": round(zysk_netto_spolki, 2),
                        "zysk na rękę wspólników": round(zysk_wspolnicy_na_reke, 2)
                    })
                else:
                    # CIT klasyczny
                    cit_klasyczny_val = oblicz_cit_klasyczny(
                        dochod_spolki_cit,
                        maly_podatnik_spolka,
                        0
                    )
                    zysk_po_cit = dochod_spolki_cit - cit_klasyczny_val
                    if zysk_po_cit < 0:
                        zysk_po_cit = 0

            
                    # PIT od wypłat
                    total_pit_od_wyplat = 0

                    # Sumujemy wypłaty typu "skala" oraz zbieramy pozostałe wypłaty do dalszego przetwarzania
                    suma_skala = 0
                    stawki_skala = None
                    skladka_skala = None
                    debug_info = []

                    inne_wyplaty = []  # lista wypłat innych niż "skala"

                    for rodz, kwota_wyp in wyplaty_dict.items():
                        typ, stawki, skladka = oblicz_podatek_od_wyplaty(rodz, kwota_wyp, maly_podatnik_spolka, cit_estonski=False)
                        if typ == "skala":
                            suma_skala += kwota_wyp
                            stawki_skala = stawki  # zakładamy, że dla wypłat "skala" stawki są identyczne
                            skladka_skala = skladka
                            debug_info.append(f"Wypłata '{rodz}': kwota = {kwota_wyp} zł, stawki = {stawki}, składka = {skladka}")
                        else:
                            # Zapisujemy wypłaty inne niż "skala" do dalszego przetwarzania
                            inne_wyplaty.append((rodz, kwota_wyp, stawki, skladka))

                    st.write("[DEBUG] Szczegóły wypłat typu 'skala':", debug_info)
                    st.write(f"[DEBUG] Łączna suma wypłat typu 'skala': {suma_skala} zł")

                    # Obliczamy PIT dla łącznej kwoty wypłat "skala"
                    if stawki_skala is not None:
                        if suma_skala <= 120000:
                            spit_skala = suma_skala * stawki_skala[0]
                        else:
                            spit_skala = 120000 * stawki_skala[0] + (suma_skala - 120000) * stawki_skala[1]
                        if skladka_skala:
                            spit_skala += suma_skala * skladka_skala
                        st.write(f"[DEBUG] Obliczony PIT wg skali dla łącznej kwoty {suma_skala} zł wynosi: {spit_skala} zł")
                    else:
                        spit_skala = 0

                    total_pit_od_wyplat += spit_skala

                    # Przetwarzamy pozostałe typy wypłat (np. "ryczalt", "dywidenda", "faktura_jdg" itd.)
                    for rodz, kwota_wyp, stawki, skladka in inne_wyplaty:
                        pit_local = 0
                        if rodz == "ryczalt":
                            if kwota_wyp <= 100000:
                                pit_local = kwota_wyp * stawki[0]
                            else:
                                pit_local = 100000 * stawki[0] + (kwota_wyp - 100000) * stawki[1]
                        elif rodz == "dywidenda":
                            # Najpierw obliczamy kwotę zwolnienia (50% kwoty, maksymalnie 60k)
                            base = kwota_wyp
                            possible_exempt = 0.5 * base
                            if possible_exempt > 60000:
                                possible_exempt = 60000
                            taxable = base - possible_exempt
                            if taxable < 0:
                                taxable = 0
                            pit_local = taxable * 0.19
                        elif rodz == "faktura_jdg":
                            pit_local = kwota_wyp * stawki[0]
                        else:
                            pit_local = kwota_wyp * stawki[0]

                        total_pit_od_wyplat += pit_local


                        total_pit_od_wyplat += pit_local

                    podatki_lacznie = cit_klasyczny_val + total_pit_od_wyplat
                    zysk_netto_spolki = zysk_po_cit
                    if zysk_netto_spolki < 0:
                        zysk_netto_spolki = 0
                    zysk_wspolnicy_na_reke = suma_wyplat - total_pit_od_wyplat
                    if zysk_wspolnicy_na_reke < 0:
                        zysk_wspolnicy_na_reke = 0

                    zoo_rows.append({
                        "Spółka": "Spółka z o.o. (klasyczny CIT)",
                        "podatek CIT": round(cit_klasyczny_val, 2),
                        "podatek od wypłat (PIT)": round(total_pit_od_wyplat, 2),
                        "podatki łącznie": round(podatki_lacznie, 2),
                        "zysk netto spółki": round(zysk_netto_spolki, 2),
                        "zysk na rękę wspólników": round(zysk_wspolnicy_na_reke, 2)
                    })

                df_zoo = pd.DataFrame(zoo_rows)
                st.subheader("Wyniki - Spółka z o.o.")
                st.dataframe(df_zoo, use_container_width=True)

            if "Spółka Komandytowa (CIT)" not in spolki_cit:
            # Ujęcie kosztów wypłat (dla wybranych rodzajów wypłat)
                koszty_wyplat = 0
                for rodz in rodzaje_wyplat:
                    if rodz in ["powołanie do zarządu", "umowa o pracę"]:
                        koszty_wyplat += wyplaty_dict[rodz]
                dochod_kom = (przychody - koszty - koszt_ksieg_spolka) - koszty_wyplat
                if dochod_kom < 0:
                    dochod_kom = 0

                zus_kom = oblicz_zus(typ_zusu, dochod_kom, forma_opodatkowania="skala")
                minimalna_skladka_zdrowotna = 770 * 12  # 770 zł/miesięcznie
                if zus_kom["skladka_zdrowotna"] < minimalna_skladka_zdrowotna:
                    zus_kom["skladka_zdrowotna"] = minimalna_skladka_zdrowotna

                # 3b) Spółka komandytowa (CIT)
                # ===== ZAMIENIONY FRAGMENT DLA SPÓŁKI KOMANDYTOWEJ (CIT) =====
            if "Spółka Komandytowa (CIT)" in spolki_cit:
                # Ujęcie kosztów wypłat (dla wybranych rodzajów wypłat)
                koszty_wyplat = 0
                for rodz in rodzaje_wyplat:
                    if rodz in ["powołanie do zarządu", "umowa o pracę"]:
                        koszty_wyplat += wyplaty_dict[rodz]
                dochod_kom = (przychody - koszty - koszt_ksieg_spolka) - koszty_wyplat
                if dochod_kom < 0:
                    dochod_kom = 0
                # Oblicz składki ZUS dla spółki komandytowej (analogicznie jak dla JDG)
                zus_kom = oblicz_zus(typ_zusu, dochod_kom, forma_opodatkowania="skala")
                minimalna_skladka_zdrowotna = 770 * 12  # 770 zł/miesięcznie
                if zus_kom["skladka_zdrowotna"] < minimalna_skladka_zdrowotna:
                    zus_kom["skladka_zdrowotna"] = minimalna_skladka_zdrowotna
                # Wybór CIT estońskiego lub klasycznego – tak jak dla sp. z o.o.
                if cit_estonski:
                    dochod_kom = (przychody - koszty - 2* koszt_ksieg_spolka) - koszty_wyplat
                    suma_wyplat = sum(wyplaty_dict.values())
                    cit_kom, info_esto = oblicz_cit_estonski(
                        dochod_kom,
                        maly_podatnik_spolka,
                        0,
                        suma_wyplat
                    )
                else:
                    stawka_cit_kom = 0.09 if maly_podatnik_spolka else 0.19
                    cit_kom = dochod_kom * stawka_cit_kom

                # Obliczenie zysku po CIT (pozostającego w spółce)
                zysk_po_cit = dochod_kom - cit_kom
                if zysk_po_cit < 0:
                    zysk_po_cit = 0

                # Ustalamy, który wspólnik jest komplementariuszem – ten o największym udziale
                idx_komplementariusz = np.argmax(udzialy_list)

                # Podział wypłat: zakładamy, że wypłaty (ze wszystkich rodzajów) są dystrybuowane proporcjonalnie wg udziałów.
                # Dla każdej wypłaty stosujemy:
                #   - Dla **dywidendy**:
                #         * Komplementariusz: naliczenie 19% PIT od wypłaty, z odliczeniem CIT (przypisanego proporcjonalnie).
                #         * Komandytariusze: mechanizm 50% zwolnienia – czyli 50% wypłaty zwalniamy (maks. do 60 000 zł),
                #           a od reszty naliczamy 19% PIT.
                #   - Dla innych rodzajów wypłat: analogicznie – tylko komplementariusz otrzymuje odliczenie CIT,
                #     komandytariusze korzystają z 50% zwolnienia.
                partner_pit = [0] * len(udzialy_list)
                partner_gross = [0] * len(udzialy_list)
                for rodz, kwota_wyp in wyplaty_dict.items():
                    for i, udz in enumerate(udzialy_list):
                        payout = kwota_wyp * (udz / 100.0)
                        partner_gross[i] += payout
                        if rodz == "dywidenda":
                            if i == idx_komplementariusz:
                                # Dla komplementariusza: stosujemy CIT odliczenie – nie stosujemy mechanizmu 50% zwolnienia
                                pit_value = payout * 0.19 - (cit_kom * (udz / 100.0))
                                pit_value = max(pit_value, 0)
                            else:
                                # Dla komandytariuszy: stosujemy mechanizm 50% zwolnienia (maks. 60 000 zł)
                                exemption = min(0.5 * payout, 60000)
                                taxable = payout - exemption
                                pit_value = taxable * 0.19
                            partner_pit[i] += pit_value
                        else:
                            # Dla pozostałych rodzajów wypłat – analogicznie:
                            if i == idx_komplementariusz:
                                pit_value = payout * 0.19 - (cit_kom * (udz / 100.0))
                                pit_value = max(pit_value, 0)
                            else:
                                exemption = min(0.5 * payout, 60000)
                                taxable = payout - exemption
                                pit_value = taxable * 0.19
                            partner_pit[i] += pit_value

                total_pit_od_wyplat = sum(partner_pit)
                podatki_lacznie = cit_kom + total_pit_od_wyplat
                suma_wyplat = sum(wyplaty_dict.values())
                zysk_spolki_netto = zysk_po_cit  # w spółce pozostaje zysk po CIT
                zysk_na_reke = suma_wyplat - total_pit_od_wyplat
                if zysk_na_reke < 0:
                    zysk_na_reke = 0

                # Budujemy tabelę wyników – szczegółowo dla poszczególnych wspólników
                rows_kom = []
                for i, udz in enumerate(udzialy_list):
                    net = partner_gross[i] - partner_pit[i]
                    role = "Komplementariusz" if i == idx_komplementariusz else "Komandytariusz"
                    rows_kom.append({
                        "Wspólnik": f"Wspólnik {i+1} ({role})",
                        "Udział %": udz,
                        "Wypłata brutto": round(partner_gross[i], 2),
                        "Podatek PIT (zł)": round(partner_pit[i], 2),
                        "Wypłata netto": round(net, 2)
                    })

                zysk_przed_podatkiem = cit_kom + zysk_spolki_netto
                df_komandytowa = pd.DataFrame(rows_kom)
                df_komandytowa["Podatek CIT"] = round(cit_kom, 2)
                df_sp_koman = {
                    'Podatek CIT': [round(cit_kom, 2)],
                    'Zysk po CIT': [round(zysk_spolki_netto, 2)]
                }

                st.subheader("Wyniki - Spółka Komandytowa (CIT)" + (" (estoński)" if cit_estonski else " (klasyczny)"))
                st.dataframe(df_sp_koman, use_container_width=True)

                st.subheader("Komplementariusz i Komandytariusz")
                st.dataframe(df_komandytowa[["Wspólnik", "Udział %", "Wypłata brutto", "Podatek PIT (zł)", "Wypłata netto"]], use_container_width=True)
            # ===== KONIEC ZAMIENIONEGO FRAGMENTU =====



            # -------------------------
            # Tabela podsumowująca (opcjonalnie)
            # -------------------------
            st.markdown("### (Opcjonalne) Porównanie zbiorcze")

            # --- DODATKOWY BLOK: Podsumowanie zbiorcze i wykresy ---

            # Inicjujemy listę na dane podsumowujące
            summary_data = []

            # 1. Podsumowanie dla form JDG
            if 'JDG - Skala' in formy_jdg_list:
                zus_skala = oblicz_zus(typ_zusu, dochod_jdg_po_ksieg, "skala")
                summary_data.append({
                    "Forma": "JDG - Skala",
                    "Zysk brutto": dochod_jdg_po_ksieg,
                    "Podatek CIT": 0,
                    "Podatek PIT": pit_skala,
                    "Podatki Łącznie": pit_skala,
                    "ZUS": zus_skala["koszt_zus"],
                    "Składka Zdrowotna": zus_skala["skladka_zdrowotna"],
                    "Zysk Netto Działalności": dochod_jdg_po_ksieg-pit_skala - zus_skala["koszt_zus"] - zus_skala["skladka_zdrowotna"],  # dla JDG zysk netto = zysk na rękę
                    "Zysk na rękę wspólników": dochod_jdg_po_ksieg-pit_skala - zus_skala["koszt_zus"] - zus_skala["skladka_zdrowotna"]
                })

            if 'JDG - Liniowy' in formy_jdg_list:
                zus_liniowy = oblicz_zus(typ_zusu, dochod_jdg_po_ksieg, "liniowy")
                summary_data.append({
                    "Forma": "JDG - Liniowy",
                    "Zysk brutto": dochod_jdg_po_ksieg,
                    "Podatek CIT": 0,
                    "Podatek PIT": pit_lin,
                    "Podatki Łącznie": pit_lin,
                    "ZUS": zus_liniowy["koszt_zus"],
                    "Składka Zdrowotna": zus_liniowy["skladka_zdrowotna"],
                    "Zysk Netto Działalności": dochod_jdg_po_ksieg-pit_lin - zus_liniowy["koszt_zus"] - zus_liniowy["skladka_zdrowotna"],  
                    "Zysk na rękę wspólników": dochod_jdg_po_ksieg-pit_lin - zus_liniowy["koszt_zus"] - zus_liniowy["skladka_zdrowotna"]
                })

            if 'JDG - Ryczałt' in formy_jdg_list:
                zus_rycz = oblicz_zus(typ_zusu, dochod_jdg_po_ksieg, "ryczałt")
                summary_data.append({
                    "Forma": "JDG - Ryczałt",
                    "Zysk brutto": dochod_jdg_po_ksieg,
                    "Podatek CIT": 0,
                    "Podatek PIT": pit_ryczalt,
                    "Podatki Łącznie": pit_ryczalt,
                    "ZUS": zus_rycz["koszt_zus"],
                    "Składka Zdrowotna": zus_rycz["skladka_zdrowotna"],
                    "Zysk Netto Działalności": dochod_jdg_po_ksieg-pit_ryczalt - zus_rycz["koszt_zus"] - zus_rycz["skladka_zdrowotna"],
                    "Zysk na rękę wspólników": dochod_jdg_po_ksieg-pit_ryczalt - zus_rycz["koszt_zus"] - zus_rycz["skladka_zdrowotna"]
                })

            # 2. Podsumowanie dla spółek PIT
            # (Dla każdej spółki PIT korzystamy z tabeli zapisanej w all_sp_pit_tables)
            for sp, df_pit in all_sp_pit_tables.items():
                # Z tabeli wybieramy wiersz zbiorczy – przyjmujemy, że został dodany jako ostatni w df_pit
                if "Zysk NETTO spółki (po PIT)" in df_pit["Wspólnik"].values:
                    zysk_netto_pit = df_pit.loc[df_pit["Wspólnik"] == "Zysk NETTO spółki (po PIT)", "Podatek PIT (zł)"].values[0]
                else:
                    zysk_netto_pit = 0
                # Sumujemy PIT dla wspólników (wszystkie wiersze poza wierszem zbiorczym)
                pit_partner = df_pit[df_pit["Wspólnik"] != "Zysk NETTO spółki (po PIT)"]["Podatek PIT (zł)"].sum()
                summary_data.append({
                    "Forma": sp + " (PIT)",
                    "Zysk brutto": dochod_spolki_pit,
                    "Podatek CIT": 0,
                    "Podatek PIT": pit_partner,
                    "Podatki Łącznie": pit_partner,
                    "ZUS": zus_pit["koszt_zus"],
                    "Składka Zdrowotna": zus_pit["skladka_zdrowotna"],
                    "Zysk Netto Działalności": zysk_netto_pit - zus_pit["koszt_zus"] - zus_pit["skladka_zdrowotna"],
                    "Zysk na rękę wspólników": zysk_netto_pit - zus_pit["koszt_zus"] - zus_pit["skladka_zdrowotna"]
                })

            # 3. Podsumowanie dla spółek CIT – Spółka z o.o.
            if not df_zoo.empty:
                # Przyjmujemy, że df_zoo zawiera tylko jeden wiersz wynikowy
                row_zoo = df_zoo.iloc[0]
                summary_data.append({
                    "Forma": row_zoo["Spółka"],
                    "Zysk brutto": dochod_spolki_cit,
                    "Podatek CIT": row_zoo["podatek CIT"],
                    "Podatek PIT": row_zoo["podatek od wypłat (PIT)"],
                    "Podatki Łącznie": row_zoo["podatki łącznie"],
                    "ZUS": zus_kom["koszt_zus"],
                    "Składka Zdrowotna": minimalna_skladka_zdrowotna,
                    "Zysk Netto Działalności": row_zoo.get("zysk spółki po CIT", row_zoo.get("zysk netto spółki")) - zus_kom["koszt_zus"] - minimalna_skladka_zdrowotna,
                    "Zysk na rękę wspólników": row_zoo["zysk na rękę wspólników"]
                })

            if cit_estonski and not df_zoo.empty:
                summary_data.append({
                    "Forma": 'Spółka z o.o. na klasycznym CIT',
                    "Zysk brutto": dochod_spolki_cit + koszt_ksieg_spolka,
                    "Podatek CIT": cit_klasyczny_val,
                    "Podatek PIT": zoo_rows[1]["podatek od wypłat (PIT)"],
                    "Podatki Łącznie": zoo_rows[1]["podatki łącznie"],
                    "ZUS": zus_kom["koszt_zus"],
                    "Składka Zdrowotna": minimalna_skladka_zdrowotna,
                    "Zysk Netto Działalności": zoo_rows[1]["zysk spółki po CIT"] - zus_kom["koszt_zus"] - minimalna_skladka_zdrowotna,
                    "Zysk na rękę wspólników": zoo_rows[1]["zysk na rękę wspólników"]
                })

            # 4. Podsumowanie dla spółek CIT – Spółka komandytowa
            if "Spółka Komandytowa (CIT)" in spolki_cit:
                summary_data.append({
                    "Forma": "Spółka Komandytowa",
                    "Zysk brutto": dochod_kom,
                    "Podatek CIT": cit_kom,
                    "Podatek PIT": total_pit_od_wyplat,
                    "Podatki Łącznie": cit_kom + total_pit_od_wyplat,
                    "ZUS": zus_kom["koszt_zus"],
                    "Składka Zdrowotna": minimalna_skladka_zdrowotna,
                    "Zysk Netto Działalności": zysk_spolki_netto - zus_kom["koszt_zus"] - minimalna_skladka_zdrowotna,
                    "Zysk na rękę wspólników": zysk_na_reke
                })

            if cit_estonski:
                summary_data.append({
                    "Forma": 'Spółka Komandytowa na klasycznym CIT',
                    "Zysk brutto": dochod_kom + koszt_ksieg_spolka,
                    "Podatek CIT": cit_klasyczny_val,
                    "Podatek PIT": total_pit_od_wyplat,
                    "Podatki Łącznie": total_pit_od_wyplat + cit_klasyczny_val,
                    "ZUS": zus_kom["koszt_zus"],
                    "Składka Zdrowotna": minimalna_skladka_zdrowotna,
                    "Zysk Netto Działalności": (dochod_kom + koszt_ksieg_spolka) - zus_kom["koszt_zus"] - minimalna_skladka_zdrowotna -  cit_klasyczny_val ,
                    "Zysk na rękę wspólników": zysk_na_reke
                })


            # Tworzymy zbiorczą tabelkę podsumowującą
            df_summary = pd.DataFrame(summary_data)

            st.markdown("### Podsumowanie porównawcze")
            st.dataframe(df_summary, use_container_width=True)

            # --- Wykresy słupkowe ---

            # Wykres: Zysk Netto Spółki
            fig_netto_spolki = px.bar(
                df_summary,
                x="Forma",
                y="Zysk Netto Działalności",
                title="Zysk Netto Działalności",
                labels={"Zysk Netto Spółki": "Zysk Netto Działalności (zł)", "Forma": "Forma działalności"}
            )
            st.plotly_chart(fig_netto_spolki, use_container_width=True)

            # Wykres: Zysk na rękę wspólników
            fig_wspolnicy = px.bar(
                df_summary,
                x="Forma",
                y="Zysk na rękę wspólników",
                title="Zysk na rękę wspólników",
                labels={"Zysk na rękę wspólników": "Zysk na rękę wspólników (zł)", "Forma": "Forma działalności"}
            )
            st.plotly_chart(fig_wspolnicy, use_container_width=True)




            # Można stworzyć uproszczoną tabelę finalną; 
            # tutaj, aby uprościć, pomijamy implementację w szczegółach.
            # ...

            # -------------------------
            # PRZYCISK POBRANIA EXCEL
            # -------------------------
            # Initialize all possible DataFrames (even if empty)
            df_komandytowa = pd.DataFrame()  # Add this line
            df_jdg = pd.DataFrame()
            df_zoo = pd.DataFrame()
            # ... initialize other DataFrames as needed ...
            st.subheader("Pobierz raport w Excel")

            def generuj_plik_excel():
                output = io.BytesIO()
                with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                    if not df_jdg.empty:
                        df_jdg.to_excel(writer, sheet_name="JDG", index=False)

                    for sp, df_pit in all_sp_pit_tables.items():
                        if not df_pit.empty:
                            nazwa_sheet = sp.replace(" ", "_").replace(".", "")
                            df_pit.to_excel(writer, sheet_name=nazwa_sheet, index=False)

                    if not df_zoo.empty:
                        df_zoo.to_excel(writer, sheet_name="Sp_zoo", index=False)

                    if not df_komandytowa.empty:
                        df_komandytowa.to_excel(writer, sheet_name="Komp + Komand", index=False)

                    if "Spółka Komandytowa (CIT)" in spolki_cit:
                        df_sp_koman_df = pd.DataFrame(df_sp_koman)
                        if not df_sp_koman_df.empty:
                            df_sp_koman_df.to_excel(writer, sheet_name="Sp_komandytowa", index=False)



                    if not df_summary.empty:
                        df_summary.to_excel(writer, sheet_name="Podsumowanie", index=False)

                    workbook = writer.book
                    # ZMIANA WG FEEDBACKU #9
                    # Rozszerzamy szerokość kolumn
                    for sheet_name in writer.sheets:
                        worksheet = writer.sheets[sheet_name]
                        worksheet.set_column("A:Z", 25)

                output.seek(0)
                return output

            st.download_button(
                label="Pobierz raport Excel",
                data=generuj_plik_excel(),
                file_name="raport.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

    elif is_logged_in == True and st.experimental_user.get("email_verified") and st.experimental_user.get("email") not in emails_list:
        st.warning("Twoje konto nie ma dostępu do tej aplikacji :/")
    else:
        st.info("Zaloguj się na konto google które ma dostęp do tej aplikacji.")



if __name__ == "__main__":
    main()
