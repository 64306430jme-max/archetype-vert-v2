import io
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Archétype Vert", layout="wide")

PROFILS = ["Entreprise (PME / ETI)", "Collectivité territoriale", "Structure ESS / Association"]

DECISIONS_PAR_PROFIL = {
    "Entreprise (PME / ETI)": [
        "Bâti, ouvertures & isolation (m²)",
        "Parc de véhicules & flotte",
        "Télétravail & organisation",
        "Équipements énergétiques & GTB",
        "Achats bas-carbone & circularité",
        "Autre décision (saisie libre)",
    ],
    "Collectivité territoriale": [
        "Rénovation patrimoine public / écoles (m²)",
        "Éclairage public LED & pilotage",
        "Mobilité douce / pistes cyclables",
        "Flotte municipale / technique",
        "Restauration collective & achats",
        "Autre décision (saisie libre)",
    ],
    "Structure ESS / Association": [
        "Rénovation locaux / tiers-lieu (m²)",
        "Mobilité salariés & bénévoles",
        "Télétravail & mutualisation",
        "Réemploi, achats & déchets",
        "Autre décision (saisie libre)",
    ],
}

PCG_MAPPING = [
    (("6061",), "Énergie, eau & carburants (6061)", 1450.0),
    (("601", "602"), "Matières premières & fournitures (601/602)", 480.0),
    (("604", "611"), "Sous-traitance & prestations (604/611)", 220.0),
    (("624",), "Transports de biens / fret (624)", 950.0),
    (("625",), "Déplacements & missions (625)", 650.0),
    (("21",), "Immobilisations / travaux / matériel (21x)", 380.0),
]

if "dossier" not in st.session_state:
    st.session_state.dossier = {
        "nom": "SAS Armor Matériaux & Énergie",
        "profil": "Entreprise (PME / ETI)",
        "preuves_ok": False,
        "ges_n3": 680.0,
        "ges_n1": 635.0,
        "ges_t0": 612.0,
        "energie_t0": 1350.0,
        "prix_mwh": 125.0,
        "horizon": 7,
        "decisions": [
            {
                "nom": "Isolation & ouvertures atelier",
                "capex_brut": 240.0,
                "aides": 80.0,
                "opex_var": -4.0,
                "ges_evites": 95.0,
                "gain_mwh": 240.0,
                "prudence": 10.0,
            }
        ],
        "prix_comp": 45.0,
        "objectif_pct": 30.0,
    }

d = st.session_state.dossier

# Barre latérale
st.sidebar.title("Archétype Vert")
d["nom"] = st.sidebar.text_input("Nom du dossier", value=d["nom"])
d["profil"] = st.sidebar.selectbox("Profil d'entité", PROFILS, index=PROFILS.index(d["profil"]))
d["preuves_ok"] = st.sidebar.checkbox("Preuves / bilans validés", value=d["preuves_ok"])

st.title(f"Archétype Vert — {d['nom']}")
st.caption(f"Profil : {d['profil']} | Mode natif stabilisé")

t1, t2, t3, t4 = st.tabs([
    "1. Données & 3 Horizons",
    "2. Décisions & Neutralité",
    "3. Normes (Étape 2)",
    "4. Trajectoires & Note (Étape 2)",
])

with t1:
    methode = st.radio(
        "Méthode d'entrée des données :",
        ["1. Bilan GES (diagnostiqueur)", "2. Import comptes (CSV / Excel)", "3. Factures & activité"],
        horizontal=True,
    )

    if methode == "2. Import comptes (CSV / Excel)":
        up = st.file_uploader("Fichier comptable (.csv ou .xlsx)", type=["csv", "xlsx"])
        if up is not None:
            try:
                df = pd.read_excel(up) if up.name.lower().endswith(".xlsx") else pd.read_csv(io.StringIO(up.getvalue().decode("utf-8", errors="replace")), sep=None, engine="python")
                st.dataframe(df.head(5), use_container_width=True)
                st.info("Fichier lu avec succès. Utilisez les champs ci-dessous pour ajuster T0 si besoin.")
            except Exception as e:
                st.error(f"Erreur de lecture : {e}")

    elif methode == "3. Factures & activité":
        c1, c2, c3, c4 = st.columns(4)
        elec = c1.number_input("Électricité (MWh/an)", min_value=0.0, value=650.0, step=25.0)
        gaz = c2.number_input("Gaz / fioul (MWh/an)", min_value=0.0, value=700.0, step=25.0)
        carb = c3.number_input("Carburants (L/an)", min_value=0.0, value=35000.0, step=500.0)
        ach = c4.number_input("Achats (k€/an)", min_value=0.0, value=1200.0, step=50.0)
        ges_est = round((elec * 55 + gaz * 227 + carb * 2.7 + ach * 280) / 1000.0, 1)
        st.write(f"**Estimation calculée :** {ges_est} tCO2e / an")
        if st.button("Appliquer cette estimation aux 3 horizons"):
            d["ges_t0"] = ges_est
            d["ges_n1"] = round(ges_est * 1.04, 1)
            d["ges_n3"] = round(ges_est * 1.12, 1)
            d["energie_t0"] = round(elec + gaz, 1)
            st.rerun()

    st.markdown("---")
    h1, h2, h3 = st.columns(3)
    with h1:
        st.subheader("1. Rétrospectif")
        d["ges_n3"] = st.number_input("GES N-3 (tCO2e/an)", min_value=0.0, value=float(d["ges_n3"]), step=10.0)
        d["ges_n1"] = st.number_input("GES N-1 (tCO2e/an)", min_value=0.0, value=float(d["ges_n1"]), step=10.0)
    with h2:
        st.subheader("2. État des lieux (T0)")
        d["ges_t0"] = st.number_input("GES T0 (tCO2e/an)", min_value=0.0, value=float(d["ges_t0"]), step=10.0)
        d["energie_t0"] = st.number_input("Énergie T0 (MWh/an)", min_value=0.0, value=float(d["energie_t0"]), step=50.0)
        d["prix_mwh"] = st.number_input("Prix énergie (€/MWh)", min_value=0.0, value=float(d["prix_mwh"]), step=5.0)
    with h3:
        st.subheader("3. Projection")
        d["horizon"] = st.number_input("Horizon (années)", 1, 20, int(d["horizon"]), 1)
        d["objectif_pct"] = st.slider("Objectif réduction GES (%)", 0, 90, int(d["objectif_pct"]))

with t2:
    ges_evites_net = sum(x["ges_evites"] * (1 - x["prudence"] / 100.0) for x in d["decisions"])
    reste_neutralite = max(0.0, d["ges_t0"] - ges_evites_net)
    cout_neutralite = round(reste_neutralite * d["prix_comp"] / 1000.0, 1)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Émissions T0", f"{d['ges_t0']:.0f} t/an")
    m2.metric("GES évités nets", f"-{ges_evites_net:.1f} t/an")
    m3.metric("Reste neutralité", f"{reste_neutralite:.1f} t/an")
    m4.metric("Coût neutralité", f"{cout_neutralite:.1f} k€/an")

    st.markdown("---")
    fam = st.selectbox("Type de décision", DECISIONS_PAR_PROFIL[d["profil"]])
    with st.form("ajout_dec"):
        nom_dec = st.text_input("Intitulé", value="" if "libre" in fam else fam)
        c1, c2, c3 = st.columns(3)
        capex = c1.number_input("CAPEX brut (k€)", min_value=0.0, value=100.0, step=10.0)
        aides = c1.number_input("Aides / CEE (k€)", min_value=0.0, value=30.0, step=10.0)
        opex = c2.number_input("Var. OPEX hors én. (k€/an)", value=-5.0, step=2.0)
        prudence = c2.slider("Prudence / effet rebond (%)", 0, 50, 10)
        ges = c3.number_input("GES évités bruts (t/an)", min_value=0.0, value=40.0, step=5.0)
        mwh = c3.number_input("Gain énergie (MWh/an)", min_value=0.0, value=100.0, step=10.0)
        if st.form_submit_button("Ajouter la décision"):
            d["decisions"].append({
                "nom": nom_dec.strip() or fam,
                "capex_brut": capex,
                "aides": aides,
                "opex_var": opex,
                "ges_evites": ges,
                "gain_mwh": mwh,
                "prudence": prudence,
            })
            st.rerun()

    if d["decisions"]:
        st.dataframe(pd.DataFrame(d["decisions"]), use_container_width=True)
        if st.button("Supprimer la dernière décision"):
            d["decisions"].pop()
            st.rerun()

with t3:
    st.info("Onglet 3 (Normes & risques détaillés) prêt à être ajouté dès que vous confirmez que cet affichage fonctionne.")

with t4:
    st.info("Onglet 4 (Trajectoires Carbone & Économique + Note décomposée) prêt à être ajouté dès que vous confirmez que cet affichage fonctionne.")
