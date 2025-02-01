import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import io
from typing import Optional

st.set_page_config(
    layout="centered",
    page_title="Kalkulator Opłacalności Formy Opodatkowania",
    page_icon="📈",
    initial_sidebar_state='expanded'
)

with st.sidebar:
    st.image("kb_logo_tsp.png", width=250)
# ==============================
#           FUNKCJE
# ==============================

def oblicz_podatek_skala(dochod, ulgi=0, wspolne=False):
    if wspolne:
        dochod = dochod / 2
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

def oblicz_podatek_liniowy(dochod, ulgi=0, wspolne=False):
    if wspolne:
        dochod = dochod / 2
    podatek = dochod * 0.19
    podatek = max(podatek - ulgi, 0)
    if wspolne:
        return podatek * 2
    return podatek

def oblicz_ryczalt(przychody_czesciowe, ulgi=0, wspolne=False):
    if wspolne:
        przychody_czesciowe = [(kw / 2, st) for kw, st in przychody_czesciowe]
    podatek = 0
    for (kwota, stawka) in przychody_czesciowe:
        podatek += kwota * stawka
    podatek = max(podatek - ulgi, 0)
    if wspolne:
        return podatek * 2
    return podatek

def oblicz_cit_klasyczny(dochod_spolki, maly_podatnik_spolka=False, dodatkowe_koszty=0):
    if dochod_spolki < 0:
        return 0
    return (dochod_spolki - dodatkowe_koszty) * (0.09 if maly_podatnik_spolka else 0.19)

def oblicz_cit_estonski(dochod_spolki, maly_podatnik_spolka=False, dodatkowe_koszty=0, przewidywana_wyplata=0):
    if dochod_spolki < 0:
        return 0, ""
    dochod = dochod_spolki - dodatkowe_koszty
    if przewidywana_wyplata == 0:
        return 0, "Brak przewidywanej wypłaty. CIT estoński nie jest naliczany."
    if maly_podatnik_spolka:
        return dochod * 0.10, "Estoński CIT (mały podatnik = 10%)"
    else:
        return dochod * 0.20, "Estoński CIT (duży podatnik = 20%)"

def oblicz_dywidenda_estonska(zysk_wyplacany, cit_zaplacony, maly_podatnik_spolka=False):
    """
    Zwrot max(0, podatek_nominalny - odliczenie),
    tak aby podatek nie był ujemny.
    """
    if zysk_wyplacany <= 0:
        return 0
    podatek_nominalny = zysk_wyplacany * 0.19
    if maly_podatnik_spolka:
        odliczenie = 0.90 * cit_zaplacony
    else:
        odliczenie = 0.70 * cit_zaplacony

    return max(0, podatek_nominalny - odliczenie)

def oblicz_podatek_od_wyplaty(rodzaj_wyplaty, zysk_wyplacany, maly_podatnik_spolka, cit_estonski):
    """
    Dodana obsługa tylko w przypadku dywidendy (jeśli cit_estonski),
    wtedy liczymy oblicz_dywidenda_estonska. W innych wypłatach estoński CIT nie daje odliczenia.
    """
    if rodzaj_wyplaty == "Faktura JDG":
        # do 120k → 12%, powyżej 120k → 19%
        if zysk_wyplacany <= 120000:
            return "faktura_jdg", [0.12], None
        else:
            return "faktura_jdg", [0.19], None

    if rodzaj_wyplaty == "świadczenia właścicielskie":
        return "skala", [0.12, 0.32], None
    elif rodzaj_wyplaty == "powołanie do zarządu":
        return "skala", [0.12, 0.32], 0.09
    elif rodzaj_wyplaty == "umowa o pracę":
        return "skala", [0.12, 0.32], 0.09
    elif rodzaj_wyplaty == "najem prywatny":
        return "ryczalt", [0.085, 0.125], None
    elif rodzaj_wyplaty == "dywidenda":
        if cit_estonski:
            # odliczenie tylko przy dywidendzie (estoński CIT)
            # (szczegółowy PIT liczony osobno w obliczeniach, 
            #  tutaj do "podatek od wypłaty" na razie przekażemy 0. 
            #  W finalnym kodzie i tak liczymy przez oblicz_dywidenda_estonska)
            return "estoński CIT", [0], None
        return "dywidenda", [0.19], None
    else:
        # "inna forma (10%)"
        return "inne", [0.10], None

# =========================================
# Nowa, uproszczona funkcja obliczania ZUS
# =========================================
def oblicz_zus(
    typ_zusu: str,
    dochod: Optional[float] = None,
    przychod: Optional[float] = None,
    forma_opodatkowania: Optional[str] = None
):
    # Stałe składki społeczne (rocznie)
    if typ_zusu == "standardowy":
        skladka_spoleczna = 21287.52
    elif typ_zusu == "preferencyjny":
        skladka_spoleczna = 8080.64
    elif typ_zusu == "maly_zus_plus":
        skladka_spoleczna = 14000
    elif typ_zusu == "zerowy":
        skladka_spoleczna = 0
    elif typ_zusu == "ulga_na_start":
        skladka_spoleczna = 0
    else:
        raise ValueError("Nieznany typ ZUS")

    # Domyślnie brak składki zdrowotnej
    skladka_zdrowotna = 0

    # Jeśli to JDG (forma_opodatkowania w [skala, liniowy, ryczałt]) - liczymy zdrowotną
    if forma_opodatkowania in ["skala", "liniowy", "ryczałt"]:
        if dochod is None or dochod < 0:
            realny_dochod = 0
        else:
            realny_dochod = dochod

        if forma_opodatkowania == "skala":
            skladka_zdrowotna = realny_dochod * 0.09
        elif forma_opodatkowania == "liniowy":
            skladka_zdrowotna = realny_dochod * 0.049
        elif forma_opodatkowania == "ryczałt":
            if realny_dochod <= 60000:
                skladka_zdrowotna = 5033.52
            elif realny_dochod <= 300000:
                skladka_zdrowotna = 8389.20
            else:
                skladka_zdrowotna = 15101.28

        if skladka_zdrowotna < 3779.52:
            skladka_zdrowotna = 3779.52

    calosc = skladka_spoleczna + skladka_zdrowotna
    return {
        "koszt_zus": round(skladka_spoleczna, 2),
        "skladka_zdrowotna": round(skladka_zdrowotna, 2),
        "calosc": round(calosc, 2)
    }


def main():
    st.title("Kalkulator Opłacalności Formy Opodatkowania")

    # ------------------------------
    #   PRZYCHODY, KOSZTY
    # ------------------------------
    with st.form("input_form"):
        st.subheader("Przychody i Koszty")
        przychody = st.slider(
            "Przewidywane roczne przychody (zł)",
            min_value=0,
            max_value=70000000,
            value=100000,
            step=1000
        )
        koszty = st.slider(
            "Przewidywane roczne koszty (zł)",
            min_value=0,
            max_value=70000000,
            value=50000,
            step=1000
        )
        dochod = max(przychody - koszty, 0)

        submit_sliders = st.form_submit_button("Zatwierdź Przychody i Koszty")
        if submit_sliders:
            st.success(f"Przychody roczne: {przychody} zł")
            st.success(f"Koszty roczne: {koszty} zł")
            st.success(f"Dochód (brutto): {dochod} zł")

    # Koszty księgowości
    st.subheader("Koszty księgowości")
    koszt_ksieg_jdg = st.number_input(
        "Koszt księgowości JDG (zł/rok)",
        value=2400.0
    )
    koszt_ksieg_spolka = st.number_input(
        "Koszt księgowości spółki (zł/rok)",
        value=4800.0
    )

    typ_zusu = st.selectbox(
        "Wybierz rodzaj ZUS:",
        ["standardowy", "ulga_na_start", "preferencyjny", "maly_zus_plus", "zerowy"]
    )

    # ------------------------------
    #   WYBÓR FORM OPODATKOWANIA (JDG)
    # ------------------------------
    st.header("Formy opodatkowania JDG")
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
                f"Przychód (JDG) {i+1} (zł)",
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

    # ------------------------------
    #   WYBÓR SPÓŁEK PIT
    # ------------------------------
    st.header("Spółki PIT")
    spolki_pit = st.multiselect(
        "Wybierz spółki PIT do porównania:",
        ["Spółka Cywilna (PIT)", "Spółka Jawna (PIT)"]
    )

    # ------------------------------
    #   WYBÓR SPÓŁEK CIT
    # ------------------------------
    st.header("Spółki CIT")
    spolki_cit = st.multiselect(
        "Wybierz spółki CIT do porównania:",
        ["Spółka z o.o. (CIT)", "Spółka Komandytowa (CIT)"]
    )

    # Udziały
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

    # Dla spółek PIT – wybór formy opodatkowania (skala/liniowy/ryczałt)
    st.subheader("Formy opodatkowania spółek PIT (jeśli wybrano powyżej)")
    formy_pit_spolek = {}
    for sp in spolki_pit:
        forma = st.selectbox(
            f"Forma opodatkowania dla {sp}",
            ["skala", "liniowy", "ryczałt"],
            key=f"form_opodatk_{sp}"
        )
        formy_pit_spolek[sp] = forma

    ryczałt_dla_pit = st.number_input(
        f"Stawka ryczałtu (dla spółki PIT w % , jeśli wybrano ryczałt)",
        value=8.5,
        min_value=0.0,
        max_value=100.0,
        step=0.1
    )

    # CIT estoński (tylko jeśli dotyczy spółki z o.o.)
    st.subheader("CIT Estoński")
    cit_estonski = st.checkbox("Czy chcesz zastosować CIT estoński dla spółki z o.o.?")

    # Mały czy duży podatnik
    st.subheader("Mały podatnik?")
    maly_podatnik_spolka = st.checkbox("Zaznacz, jeśli spółka jest małym podatnikiem")

    # Rodzaj wypłaty ze spółki z o.o.
    st.subheader("Rodzaj wypłaty ze spółki z o.o.")
    rodzaj_wyplaty = st.selectbox(
        "Rodzaj wypłaty",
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

    # Szacowana wypłata ze spółki (z o.o.)
    st.subheader("Szacowana wypłata ze spółki z o.o. (zł)")
    wyplata_przewidywana = st.number_input(
        "Przewidywana wartość wypłaty ze spółki (zł)",
        value=0.0,
        min_value=0.0,
        step=1000.0
    )

    # ------------------------------
    #   OPCJE DODATKOWE
    # ------------------------------
    st.subheader("Opcje dodatkowe")
    wspolne_rozliczenie = st.checkbox("Rozliczenie wspólne z niepracującym małżonkiem")
    ulgi_podatkowe = st.number_input(
        "Kwota ulg podatkowych (zł)",
        value=0.0,
        min_value=0.0,
        step=100.0
    )

    # ----------------------------------------
    # PRZYCISK "OBLICZ"
    # ----------------------------------------
    if st.button("Oblicz"):
        st.write("## Wyniki")

        # -------------------------------
        # Parsowanie udziałów
        # -------------------------------
        try:
            udzialy_list = [float(x.strip()) for x in udzialy_text.split(",")]
        except:
            st.error("Błędny format udziałów. Podaj procenty rozdzielone przecinkami.")
            udzialy_list = [100.0 / float(liczba_wspolnikow)] * int(liczba_wspolnikow)

        if abs(sum(udzialy_list) - 100) > 0.01:
            st.warning("Suma udziałów nie równa się 100%. Skaluję je proporcjonalnie do 100%.")
            total = sum(udzialy_list)
            udzialy_list = [u / total * 100 for u in udzialy_list]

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

        if "Skala podatkowa" in formy_jdg:
            pit_skala = oblicz_podatek_skala(dochod_jdg_po_ksieg, ulgi_podatkowe, wspolne_rozliczenie)
            netto = dochod_jdg_po_ksieg - pit_skala
            formy_jdg_list.append("JDG - Skala")
            podatki_jdg_list.append(pit_skala)
            dochod_netto_jdg_list.append(netto)

        if "Podatek liniowy" in formy_jdg:
            pit_lin = oblicz_podatek_liniowy(dochod_jdg_po_ksieg, ulgi_podatkowe, wspolne_rozliczenie)
            netto = dochod_jdg_po_ksieg - pit_lin
            formy_jdg_list.append("JDG - Liniowy")
            podatki_jdg_list.append(pit_lin)
            dochod_netto_jdg_list.append(netto)

        if "Ryczałt" in formy_jdg:
            pit_ryczalt = oblicz_ryczalt(ryczalt_data_jdg, ulgi_podatkowe, wspolne_rozliczenie)
            netto = (dochod - koszt_ksieg_jdg) - pit_ryczalt
            netto = max(netto, 0)
            formy_jdg_list.append("JDG - Ryczałt")
            podatki_jdg_list.append(pit_ryczalt)
            dochod_netto_jdg_list.append(netto)

        if len(formy_jdg_list) > 0:
            df_jdg = pd.DataFrame({
                "Forma": formy_jdg_list,
                "Podatek (zł)": podatki_jdg_list,
                "Dochód netto (zł)": dochod_netto_jdg_list
            })
            st.dataframe(df_jdg)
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
                stawka = ryczałt_dla_pit / 100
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
            else:
                for i, udz in enumerate(udzialy_list):
                    czesc_wsp = dochod_spolki_pit * (udz / 100)
                    if forma_opod == "skala":
                        pit_wsp = oblicz_podatek_skala(czesc_wsp, ulgi_podatkowe / liczba_wspolnikow, wspolne_rozliczenie)
                    elif forma_opod == "liniowy":
                        pit_wsp = oblicz_podatek_liniowy(czesc_wsp, ulgi_podatkowe / liczba_wspolnikow, wspolne_rozliczenie)
                    else:
                        pit_wsp = 0
                    pit_sum += pit_wsp
                    data_rows.append({
                        "Wspólnik": f"Wspólnik {i+1} ({udz:.1f}%)",
                        "Podatek PIT (zł)": round(pit_wsp, 2)
                    })

            zysk_netto_spolki = dochod_spolki_pit - pit_sum
            zysk_netto_spolki = max(zysk_netto_spolki, 0)
            data_rows.append({
                "Wspólnik": "Zysk NETTO spółki (po PIT)",
                "Podatek PIT (zł)": round(zysk_netto_spolki, 2)
            })

            df_sp_pit = pd.DataFrame(data_rows)
            st.dataframe(df_sp_pit)
            all_sp_pit_tables[sp] = df_sp_pit

        # ------------------------------------
        # 3. Spółki CIT (rozdzielone)
        # ------------------------------------
        st.write("### 3. Spółki CIT")

        zoo_rows = []
        komandytowa_rows = []

        for sp in spolki_cit:
            if sp == "Spółka z o.o. (CIT)":
                dodatkowe_koszty_cit = 0
                if rodzaj_wyplaty not in ["dywidenda"]:
                    dodatkowe_koszty_cit = wyplata_przewidywana

                dochod_spolki_cit = przychody - koszty - koszt_ksieg_spolka - dodatkowe_koszty_cit
                if dochod_spolki_cit < 0:
                    dochod_spolki_cit = 0

                if cit_estonski:
                    cit_zaplacony, info_cit = oblicz_cit_estonski(
                        dochod_spolki_cit,
                        maly_podatnik_spolka,
                        dodatkowe_koszty_cit,
                        wyplata_przewidywana
                    )
                    zysk_po_cit = dochod_spolki_cit - cit_zaplacony
                    zysk_po_cit = max(zysk_po_cit, 0)

                    # Tylko dywidenda pozwala na odliczenie → oblicz_dywidenda_estonska
                    pit_wypl = 0
                    if rodzaj_wyplaty == "dywidenda":
                        pit_wypl = oblicz_dywidenda_estonska(wyplata_przewidywana, cit_zaplacony, maly_podatnik_spolka)
                    else:
                        # w estońskim CIT jeżeli wypłata nie jest dywidendą → 
                        # brak odliczeń, normalne 19%? czy 12/32%? 
                        # w uproszczeniu można by uznać, że powinna być opodatkowana
                        # tak jak w "zwykłym" PIT, ale to zależy od interpretacji
                        # Tu, dla prostoty, przyjmijmy 19%:
                        pit_wypl = wyplata_przewidywana * 0.19

                    podatki_lacznie = cit_zaplacony + pit_wypl
                    zysk_netto = zysk_po_cit - wyplata_przewidywana
                    if zysk_netto < 0:
                        zysk_netto = 0

                    # Zysk na rękę wspólników = wypłata - podatek od wypłaty
                    zysk_wspolnicy_netto = wyplata_przewidywana - pit_wypl
                    if zysk_wspolnicy_netto < 0:
                        zysk_wspolnicy_netto = 0

                    zoo_rows.append({
                        "Spółka": "Spółka z o.o. (estoński CIT)",
                        "podatek CIT": round(cit_zaplacony, 2),
                        "podatek od wypłaty": round(pit_wypl, 2),
                        "podatki łącznie": round(podatki_lacznie, 2),
                        "zysk netto spółki": round(zysk_netto, 2),
                        "zysk na rękę wspólników": round(zysk_wspolnicy_netto, 2)
                    })
                else:
                    cit_klasyczny_val = oblicz_cit_klasyczny(
                        dochod_spolki_cit,
                        maly_podatnik_spolka,
                        dodatkowe_koszty_cit
                    )
                    zysk_po_cit = dochod_spolki_cit - cit_klasyczny_val
                    if zysk_po_cit < 0:
                        zysk_po_cit = 0

                    rodzaj, stawki, skladka_zdrowotna = oblicz_podatek_od_wyplaty(
                        rodzaj_wyplaty,
                        wyplata_przewidywana,
                        maly_podatnik_spolka,
                        cit_estonski=False
                    )

                    pit_od_wypl = 0
                    if rodzaj == "skala":
                        if wyplata_przewidywana <= 120000:
                            pit_od_wypl = wyplata_przewidywana * stawki[0]
                        else:
                            pit_od_wypl = 120000 * stawki[0] + (wyplata_przewidywana - 120000) * stawki[1]
                        if skladka_zdrowotna:
                            pit_od_wypl += wyplata_przewidywana * skladka_zdrowotna
                    elif rodzaj == "ryczalt":
                        if wyplata_przewidywana <= 100000:
                            pit_od_wypl = wyplata_przewidywana * stawki[0]
                        else:
                            pit_od_wypl = 100000 * stawki[0] + (wyplata_przewidywana - 100000) * stawki[1]
                    elif rodzaj == "dywidenda":
                        pit_od_wypl = wyplata_przewidywana * stawki[0]
                    elif rodzaj == "faktura_jdg":
                        pit_od_wypl = wyplata_przewidywana * stawki[0]
                    else:
                        pit_od_wypl = wyplata_przewidywana * stawki[0]

                    podatki_lacznie = cit_klasyczny_val + pit_od_wypl
                    zysk_netto = zysk_po_cit - wyplata_przewidywana
                    if zysk_netto < 0:
                        zysk_netto = 0

                    # Nowa kolumna: Zysk na rękę wspólników
                    zysk_wspolnicy_netto = wyplata_przewidywana - pit_od_wypl
                    if zysk_wspolnicy_netto < 0:
                        zysk_wspolnicy_netto = 0

                    zoo_rows.append({
                        "Spółka": "Spółka z o.o. (klasyczny CIT)",
                        "podatek CIT": round(cit_klasyczny_val, 2),
                        "podatek od wypłaty": round(pit_od_wypl, 2),
                        "podatki łącznie": round(podatki_lacznie, 2),
                        "zysk netto spółki": round(zysk_netto, 2),
                        "zysk na rękę wspólników": round(zysk_wspolnicy_netto, 2)
                    })

            elif sp == "Spółka Komandytowa (CIT)":
                # Uwzględniamy małego podatnika (9%) lub 19%
                stawka_cit_kom = 0.09 if maly_podatnik_spolka else 0.19

                dochod_kom = przychody - koszty - koszt_ksieg_spolka
                if dochod_kom < 0:
                    dochod_kom = 0

                cit_kom = dochod_kom * stawka_cit_kom
                zysk_po_cit = dochod_kom - cit_kom
                if zysk_po_cit < 0:
                    zysk_po_cit = 0

                # Komplementariusz i komandytariusze
                idx_komplementariusz = 0
                max_udzial = max(udzialy_list)
                for i, udz in enumerate(udzialy_list):
                    if udz == max_udzial:
                        idx_komplementariusz = i
                        break

                rows_kom = []
                pit_total = 0

                for i, udz in enumerate(udzialy_list):
                    kwota_zysku = zysk_po_cit * (udz / 100.0)
                    pit_wsp = kwota_zysku * 0.19  # stawka PIT 19%

                    if i == idx_komplementariusz:
                        # odliczenie CIT
                        odliczenie = cit_kom * (udz / 100.0)
                        pit_wsp = pit_wsp - odliczenie
                        if pit_wsp < 0:
                            pit_wsp = 0

                    kwota_netto = kwota_zysku - pit_wsp
                    pit_total += pit_wsp

                    rows_kom.append({
                        "Wspólnik": f"Wspólnik {i+1} {'(Komplementariusz)' if i==idx_komplementariusz else '(Komandytariusz)'}",
                        "Udział %": udz,
                        "Zysk przed PIT": round(kwota_zysku, 2),
                        "Podatek PIT (19%)": round(pit_wsp, 2),
                        "Zysk netto": round(kwota_netto, 2)
                    })

                rows_kom.append({
                    "Wspólnik": "Spółka",
                    "Udział %": 100.0,
                    "Zysk przed PIT": round(zysk_po_cit, 2),
                    "Podatek PIT (19%)": round(pit_total, 2),
                    "Zysk netto": round(zysk_po_cit - pit_total, 2)
                })

                # Dodajemy kolumnę z podatkiem CIT spółki
                # (Można dodać w postaci osobnego wiersza lub kolumny)
                # Tu dodajemy kolumnę "Podatek CIT"
                df_kom = pd.DataFrame(rows_kom)
                df_kom["Podatek CIT"] = round(cit_kom, 2)
                komandytowa_rows = df_kom.to_dict("records")  # do wyświetlenia

        # Wyświetlenie: Spółka z o.o.
        if len(zoo_rows) > 0:
            df_zoo = pd.DataFrame(zoo_rows)
            st.subheader("Spółka z o. o.")
            st.dataframe(df_zoo)
        else:
            df_zoo = pd.DataFrame()

        # Wyświetlenie: Spółka komandytowa
        if len(komandytowa_rows) > 0:
            df_komandytowa = pd.DataFrame(komandytowa_rows)
            st.subheader("Spółka komandytowa")
            st.dataframe(df_komandytowa)
        else:
            df_komandytowa = pd.DataFrame()

        # -------------------------------------------
        # TABELA ZUS i TABELA FINALNA
        # -------------------------------------------
        st.subheader("Tabelki podsumowujące")

        zus_table_rows = []
        final_table_rows = []

        # --- 1) JDG
        for i, nazwa_formy in enumerate(formy_jdg_list):
            pit_val = podatki_jdg_list[i]
            net_no_zus = dochod_netto_jdg_list[i]
            if "Skala" in nazwa_formy:
                fop = "skala"
            elif "Liniowy" in nazwa_formy:
                fop = "liniowy"
            elif "Ryczałt" in nazwa_formy:
                fop = "ryczałt"
            else:
                fop = None

            zus_jdg = oblicz_zus(typ_zusu, dochod=dochod_jdg_po_ksieg, forma_opodatkowania=fop)
            koszt_zus_jdg = zus_jdg["calosc"]

            net_after_zus = net_no_zus - koszt_zus_jdg
            if net_after_zus < 0:
                net_after_zus = 0

            # Zysk wspólników na rękę = zysk po ZUS
            # (bo JDG -> to właściciel, nie ma oddzielnego podziału)
            zysk_wspolnikow_na_reke = net_after_zus

            zus_table_rows.append({
                "Forma": nazwa_formy,
                "Roczne obciążenie ZUS": round(koszt_zus_jdg, 2),
                "Zysk przed ZUS": round(net_no_zus, 2),
                "Zysk po ZUS": round(net_after_zus, 2)
            })
            final_table_rows.append({
                "Forma": nazwa_formy,
                "Dochód przed podatkiem": round(dochod_jdg_po_ksieg, 2),
                "Całkowite obciążenie podatkowe": round(pit_val, 2),
                "Koszt ZUS": round(koszt_zus_jdg, 2),
                "Zysk na rękę spółki": round(net_after_zus, 2),
                "Zysk wspólników na rękę": round(zysk_wspolnikow_na_reke, 2)
            })

        # --- 2) Spółki PIT
        for sp in spolki_pit:
            forma_opod = formy_pit_spolek[sp]
            df_sp_pit = all_sp_pit_tables.get(sp)
            if df_sp_pit is not None and not df_sp_pit.empty:
                zysk_netto_sp = float(df_sp_pit.iloc[-1]["Podatek PIT (zł)"])  # wiersz 'Zysk NETTO spółki (po PIT)'
                zus_sp_pit = oblicz_zus(typ_zusu, dochod=dochod_spolki_pit, forma_opodatkowania=forma_opod)
                koszt_zus_sp_pit = zus_sp_pit["calosc"]

                zysk_po_zus = zysk_netto_sp - koszt_zus_sp_pit
                if zysk_po_zus < 0:
                    zysk_po_zus = 0

                # Policzmy sumę PIT
                pit_sum_local = 0
                for i in range(len(df_sp_pit) - 1):
                    pit_sum_local += float(df_sp_pit.iloc[i]["Podatek PIT (zł)"])

                # Dla spółki PIT zysk wspólników na rękę = zysk po ZUS
                zus_table_rows.append({
                    "Forma": f"{sp} ({forma_opod})",
                    "Roczne obciążenie ZUS": round(koszt_zus_sp_pit, 2),
                    "Zysk przed ZUS": round(zysk_netto_sp, 2),
                    "Zysk po ZUS": round(zysk_po_zus, 2)
                })

                final_table_rows.append({
                    "Forma": f"{sp} ({forma_opod})",
                    "Dochód przed podatkiem": round(dochod_spolki_pit, 2),
                    "Całkowite obciążenie podatkowe": round(pit_sum_local, 2),
                    "Koszt ZUS": round(koszt_zus_sp_pit, 2),
                    "Zysk na rękę spółki": round(zysk_po_zus, 2),
                    "Zysk wspólników na rękę": round(zysk_po_zus, 2)  # identyczny
                })

        # --- 3) Spółka z o.o.
        if not zoo_rows.empty if hasattr(zoo_rows, 'empty') else False:
            # jeżeli zoo_rows byłby DataFrame, ale jest listą. 
            # My zapisaliśmy do df_zoo: 
            pass

        if not df_zoo.empty:
            # Dochód spółki z o.o. to (przychody - koszty - księgowość - ewent. wypłata)
            # Ale do celów finalnej tabelki – weźmy to co mamy
            for idx in range(len(df_zoo)):
                sp_name = df_zoo.loc[idx, "Spółka"]
                podatki_lacznie = df_zoo.loc[idx, "podatki łącznie"]
                zysk_netto_spolki = df_zoo.loc[idx, "zysk netto spółki"]
                zysk_wsp_netto = df_zoo.loc[idx, "zysk na rękę wspólników"]

                # ZUS w CIT → brak, bo None w forma_opodatkowania
                zus_sp_cit_zoo = oblicz_zus(typ_zusu, dochod=0, forma_opodatkowania=None)
                koszt_zus_sp_cit_zoo = zus_sp_cit_zoo["calosc"]  # raczej 0
                zysk_po_zus = zysk_netto_spolki - koszt_zus_sp_cit_zoo
                if zysk_po_zus < 0:
                    zysk_po_zus = 0

                # "Dochód przed podatkiem" – to w uproszczeniu
                # realnie: (przychody - koszty - księg. - ewent. wypłata)
                # Podatek łącznie = CIT + PIT od wypłaty
                final_table_rows.append({
                    "Forma": sp_name,
                    "Dochód przed podatkiem": round(przychody - koszty - koszt_ksieg_spolka, 2),  # uproszczenie
                    "Całkowite obciążenie podatkowe": round(podatki_lacznie, 2),
                    "Koszt ZUS": round(koszt_zus_sp_cit_zoo, 2),
                    "Zysk na rękę spółki": round(zysk_po_zus, 2),
                    "Zysk wspólników na rękę": round(zysk_wsp_netto, 2)
                })

                zus_table_rows.append({
                    "Forma": sp_name,
                    "Roczne obciążenie ZUS": round(koszt_zus_sp_cit_zoo, 2),
                    "Zysk przed ZUS": round(zysk_netto_spolki, 2),
                    "Zysk po ZUS": round(zysk_po_zus, 2)
                })

        # --- 4) Spółka komandytowa
        if not df_komandytowa.empty:
            # Ostatni wiersz = "Suma"
            row_suma = df_komandytowa.iloc[-1]
            zysk_netto_sp_kom = float(row_suma["Zysk netto"])  # po PIT
            zysk_przed_pit_kom = float(row_suma["Zysk przed PIT"])
            cit_kom = float(row_suma["Podatek CIT"])  # nowa kolumna
            pit_wspolnikow = float(row_suma["Podatek PIT (19%)"])

            # Dochód przed podatkiem to (przychody - koszty - księgowość)
            dochod_spolki_kom = przychody - koszty - koszt_ksieg_spolka
            if dochod_spolki_kom < 0:
                dochod_spolki_kom = 0

            zus_sp_kom = oblicz_zus(typ_zusu, dochod=dochod_spolki_kom, forma_opodatkowania=None)
            koszt_zus_sp_kom = zus_sp_kom["calosc"]
            zysk_po_zus = zysk_netto_sp_kom - koszt_zus_sp_kom
            if zysk_po_zus < 0:
                zysk_po_zus = 0

            calkowite_podatki = cit_kom + pit_wspolnikow

            zus_table_rows.append({
                "Forma": "Spółka komandytowa",
                "Roczne obciążenie ZUS": round(koszt_zus_sp_kom, 2),
                "Zysk przed ZUS": round(zysk_netto_sp_kom, 2),
                "Zysk po ZUS": round(zysk_po_zus, 2)
            })

            # Dla final_table – "Zysk wspólników na rękę" = zysk po ZUS
            final_table_rows.append({
                "Forma": "Spółka komandytowa",
                "Dochód przed podatkiem": round(dochod_spolki_kom, 2),
                "Całkowite obciążenie podatkowe": round(calkowite_podatki, 2),
                "Koszt ZUS": round(zus_sp_kom["calosc"], 2),
                "Zysk na rękę spółki": round(zysk_po_zus, 2),
                "Zysk wspólników na rękę": round(zysk_po_zus, 2)
            })
        else:
            pass

        # -------------------------
        # TABELA ZUS
        # -------------------------
        if len(zus_table_rows) > 0:
            st.markdown("### Tabela obciążeń ZUS (w tym składka zdrowotna)")
            df_zus = pd.DataFrame(zus_table_rows)
            st.dataframe(df_zus)
        else:
            df_zus = pd.DataFrame()
            st.info("Brak wybranych form do wyświetlenia obciążeń ZUS.")

        # -------------------------
        # TABELA FINALNA
        # -------------------------
        if len(final_table_rows) > 0:
            st.markdown("### Tabela podsumowująca wszystkie formy działalności")
            df_final = pd.DataFrame(final_table_rows)
            st.dataframe(df_final)
        else:
            df_final = pd.DataFrame()
            st.info("Brak wybranych form do wyświetlenia w tabeli finalnej.")

        # -------------------------
        # WYKRES
        # -------------------------
        st.markdown("### Zysk spółki po odliczeniu podatków i składek")
        if not df_final.empty:
            fig = px.bar(
                df_final,
                x="Forma",
                y="Zysk na rękę spółki",
                labels={"x": "Forma działalności", "y": "Zysk na rękę (zł)"},
                title="Porównanie zysku na rękę (spółki)"
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Brak danych do wykresu.")

        # -------------------------
        # PRZYCISK POBRANIA EXCEL
        # -------------------------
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
                    df_komandytowa.to_excel(writer, sheet_name="Sp_komandytowa", index=False)
                
                if not df_zus.empty:
                    df_zus.to_excel(writer, sheet_name="ZUS", index=False)
                
                # Check if df_final exists and is not empty
                if  not df_final.empty:
                    df_final.to_excel(writer, sheet_name="FINAL", index=False)
            
            output.seek(0)
            return output

        # Create the download button
        st.download_button(
            label="Pobierz raport Excel",
            data=generuj_plik_excel(),  # Call the function to get bytes
            file_name="raport.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )


if __name__ == "__main__":
    main()
