import io
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Archétype Vert", layout="wide")

SEUIL_POSITIF = 65.0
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

NORMES = {
    "decret_tertiaire": {
        "label": "Décret Tertiaire / OPERAT (bâtiments >= 1 000 m²)",
        "desc": "Impose aux bâtiments tertiaires >= 1 000 m² de réduire leur consommation d'énergie (-40 % en 2030, -50 % en 2040, -60 % en 2050) et de déclarer leurs données chaque année sur OPERAT (ADEME).",
        "manquements": [
            "Déclaration annuelle OPERAT non effectuée",
            "Année de référence et cible non définies",
            "Absence de plan d'action chiffré vers -40 % (2030)",
        ],
        "juridique": "Mise en demeure (3 mois), amende jusqu'à 7 500 € par bâtiment et publication publique (name & shame).",
        "economique": "Dérive des charges d'énergie, perte d'aides (CEE bonifiés, Fonds Vert), décote patrimoniale.",
        "environnemental": "Maintien d'une forte intensité énergétique du bâti et retard sur la SNBC.",
    },
    "audit_energie": {
        "label": "Audit énergétique réglementaire / SME (ISO 50001)",
        "desc": "Obligation tous les 4 ans pour les entreprises dépassant les seuils (> 250 salariés ou > 50 M€ CA), sauf certification ISO 50001, pour identifier les gisements d'économies d'énergie.",
        "manquements": [
            "Audit réglementaire non réalisé ou expiré (> 4 ans)",
            "Périmètre couvert inférieur à 80 % de la facture",
            "Absence de suivi des recommandations",
        ],
        "juridique": "Sanction administrative jusqu'à 2 % du CA HT (4 % en cas de récidive).",
        "economique": "Gisements d'économies rapides (10 à 20 %) non exploités.",
        "environnemental": "Surconsommations invisibles sur les procédés et usages thermiques.",
    },
    "decret_bacs": {
        "label": "Décret BACS (pilotage & régulation CVC / GTB)",
        "desc": "Impose une Gestion Technique du Bâtiment (GTB classe A/B) pour piloter chauffage/clim/ventilation sur les systèmes > 290 kW (2025) et > 70 kW (2027), sauf ROI > 10 ans justifié.",
        "manquements": [
            "GTB classe A/B absente sur les équipements concernés",
            "Absence d'inspection périodique / suivi des dérives",
            "Pas d'étude justifiant une dérogation (ROI > 10 ans)",
        ],
        "juridique": "Non-conformité réglementaire lors des contrôles et fragilité bailleur/preneur.",
        "economique": "Perte de 15 à 25 % d'économies d'exploitation faciles sur le CVC.",
        "environnemental": "Fonctionnement inutile des équipements hors plages d'occupation.",
    },
    "taxonomie_dnsh": {
        "label": "Taxonomie européenne & principe DNSH",
        "desc": "Classification européenne des activités durables. Le principe DNSH vérifie qu'un projet bas-carbone ne cause pas de préjudice important à l'eau, la biodiversité, la circularité ou la pollution.",
        "manquements": [
            "Critères techniques non documentés pour les investissements",
            "Principe DNSH (eau, biodiversité, déchets) non vérifié",
            "Absence de preuves fournisseurs / fiches techniques",
        ],
        "juridique": "Risque de requalification d'allégations environnementales (greenwashing / directive EmpCo).",
        "economique": "Accès dégradé aux financements verts (Bpifrance, CDC, banques, Fonds Vert).",
        "environnemental": "Risque de transfert de pollution vers d'autres ressources.",
    },
    "cadre_profil": {
        "label": "Cadre profil (Budget Vert I4CE, CSRD/VSME ou ESUS/ODD)",
        "desc": "Référentiel de gouvernance propre au statut : Annexe Budget Vert (> 3 500 hab.) et SPASER pour les collectivités ; CSRD/VSME pour les entreprises ; agrément ESUS et ODD pour l'ESS.",
        "manquements": [
            "Annexe Budget Vert / reporting extra-financier non structuré",
            "Absence d'indicateurs partagés en gouvernance",
            "Données environnementales déconnectées du budget",
        ],
        "juridique": "Défaut d'annexe obligatoire (collectivités > 3 500 hab. / seuils CSRD).",
        "economique": "Perte de compétitivité dans les appels d'offres intégrant des critères RSE.",
        "environnemental": "Transition déclarative non reliée aux arbitrages financiers.",
    },
}


def calculer_annuite(capital_ke: float, taux_pct: float, duree_ans: int) -> float:
    if capital_ke <= 0 or duree_ans <= 0:
        return 0.0
    r = max(0.0, taux_pct) / 100.0
    if r == 0:
        return round(capital_ke / float(duree_ans), 1)
    return round(capital_ke * (r / (1.0 - (1.0 + r) ** (-duree_ans))), 1)


def analyser_comptes(up_file):
    try:
        if up_file.name.lower().endswith(".xlsx"):
            df = pd.read_excel(up_file)
        else:
            raw = up_file.getvalue().decode("utf-8", errors="replace")
            df = pd.read_csv(io.StringIO(raw), sep=None, engine="python")
    except Exception as e:
        return None, 0.0, f"Erreur de lecture : {e}"

    col_c, col_m = None, None
    for c in df.columns:
        cl = str(c).lower()
        if col_c is None and any(k in cl for k in ("comptenum", "compte", "racine", "pcg")):
            col_c = c
        if col_m is None and any(k in cl for k in ("debit", "montant", "solde", "charge", "ht")):
            col_m = c
    if col_c is None or col_m is None:
        return None, 0.0, "Colonnes 'Compte' et 'Montant' (ou 'Debit'/'Solde') non reconnues."

    work = df[[col_c, col_m]].copy()
    work["c_str"] = work[col_c].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    work["m_num"] = pd.to_numeric(
        work[col_m].astype(str).str.replace(" ", "", regex=False).str.replace(",", ".", regex=False),
        errors="coerce",
    ).fillna(0.0).abs()

    res, total = [], 0.0
    for prefixes, lib, fe in PCG_MAPPING:
        montant_eur = float(work.loc[work["c_str"].apply(lambda x: any(x.startswith(p) for p in prefixes)), "m_num"].sum())
        if montant_eur > 0:
            ke = round(montant_eur / 1000.0, 1)
            ges = round(ke * fe / 1000.0, 1)
            total += ges
            res.append({"Poste PCG": lib, "Montant (k€)": ke, "Ratio (kgCO2e/k€)": fe, "GES estimés (t)": ges})
    if not res:
        return None, 0.0, "Aucune racine PCG reconnue (601, 602, 604, 6061, 611, 624, 625, 21x)."
    return pd.DataFrame(res), round(total, 1), ""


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
        "dette_thermique": 480.0,
        "part_verte": 42.0,
        "valo_dechets": 68.0,
        "sobriete_fonciere": 80.0,
        "horizon": 7,
        "objectif_pct": 30.0,
        "comp_active": False,
        "part_comp_pct": 0.0,
        "prix_comp": 45.0,
        "comp_qualite": True,
        "part_emprunt": 70.0,
        "duree_emprunt": 7,
        "taux_emprunt": 3.5,
        "decisions": [
            {
                "nom": "Isolation & ouvertures atelier",
                "capex_brut": 240.0,
                "aides": 80.0,
                "opex_var": -4.0,
                "ges_evites": 95.0,
                "gain_mwh": 240.0,
                "prudence": 10.0,
            },
            {
                "nom": "Télétravail 2j/semaine (25 salariés)",
                "capex_brut": 15.0,
                "aides": 0.0,
                "opex_var": -6.0,
                "ges_evites": 29.0,
                "gain_mwh": 20.0,
                "prudence": 20.0,
            },
        ],
        "normes_statut": {
            "decret_tertiaire": "Partiel",
            "audit_energie": "Partiel",
            "decret_bacs": "Non applicable",
            "taxonomie_dnsh": "Partiel",
            "cadre_profil": "Partiel",
        },
        "normes_manquements": {
            "decret_tertiaire": ["Absence de plan d'action chiffré vers -40 % (2030)"],
            "audit_energie": ["Absence de suivi des recommandations"],
        },
        "avis_libre": "",
    }

d = st.session_state.dossier

# --- BARRE LATÉRALE ---
st.sidebar.title("Archétype Vert")
d["nom"] = st.sidebar.text_input("Nom du dossier", value=d["nom"])
d["profil"] = st.sidebar.selectbox("Profil d'entité", PROFILS, index=PROFILS.index(d["profil"]))
d["preuves_ok"] = st.sidebar.checkbox("Preuves / bilans validés", value=d["preuves_ok"])

st.title(f"Archétype Vert — {d['nom']}")
st.caption(f"Profil : {d['profil']} | Audit rétrospectif, état des lieux & projection carbone + économique")

t1, t2, t3, t4 = st.tabs([
    "1. Données & 3 Horizons",
    "2. Décisions & Neutralité",
    "3. Normes & Risques",
    "4. Trajectoires, Note & Avis",
])

# =============================================================================
# ONGLET 1
# =============================================================================
with t1:
    methode = st.radio(
        "Méthode d'entrée des données :",
        ["1. Bilan GES (diagnostiqueur)", "2. Import comptes (CSV / Excel / FEC)", "3. Factures & activité"],
        horizontal=True,
    )

    if methode == "2. Import comptes (CSV / Excel / FEC)":
        up = st.file_uploader("Fichier comptable (.csv ou .xlsx)", type=["csv", "xlsx"])
        evol_c = st.slider("Évolution annuelle estimée de l'activité sur 3 ans (%)", -15, 20, 4)
        if up is not None:
            df_c, total_c, err_c = analyser_comptes(up)
            if err_c:
                st.error(err_c)
            elif df_c is not None:
                st.dataframe(df_c, use_container_width=True)
                st.success(f"Estimation comptable : {total_c} tCO2e / an")
                if st.button("Appliquer aux 3 horizons (comptabilité)"):
                    d["ges_t0"] = total_c
                    f_n1 = 1.0 / (1.0 + evol_c / 100.0) if (1.0 + evol_c / 100.0) > 0.2 else 1.0
                    d["ges_n1"] = round(total_c * f_n1, 1)
                    d["ges_n3"] = round(total_c * (f_n1 ** 3), 1)
                    d["preuves_ok"] = False
                    st.rerun()

    elif methode == "3. Factures & activité":
        c1, c2, c3, c4 = st.columns(4)
        elec = c1.number_input("Électricité (MWh/an)", min_value=0.0, value=650.0, step=25.0)
        gaz = c2.number_input("Gaz / fioul (MWh/an)", min_value=0.0, value=700.0, step=25.0)
        carb = c3.number_input("Carburants (L/an)", min_value=0.0, value=35000.0, step=500.0)
        ach = c4.number_input("Achats (k€/an)", min_value=0.0, value=1200.0, step=50.0)
        evol_f = st.slider("Évolution annuelle moyenne sur 3 ans (%)", -15, 20, 4, key="ev_f")
        ges_est = round((elec * 55 + gaz * 227 + carb * 2.7 + ach * 280) / 1000.0, 1)
        st.write(f"**Estimation calculée :** {ges_est} tCO2e / an")
        if st.button("Appliquer cette estimation aux 3 horizons"):
            d["ges_t0"] = ges_est
            f_n1 = 1.0 / (1.0 + evol_f / 100.0) if (1.0 + evol_f / 100.0) > 0.2 else 1.0
            d["ges_n1"] = round(ges_est * f_n1, 1)
            d["ges_n3"] = round(ges_est * (f_n1 ** 3), 1)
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
        d["dette_thermique"] = st.number_input("Dette thermique bâti (k€)", min_value=0.0, value=float(d["dette_thermique"]), step=50.0)
    with h3:
        st.subheader("3. Projection & Terrain")
        d["horizon"] = st.number_input("Horizon (années)", 1, 20, int(d["horizon"]), 1)
        d["part_verte"] = st.slider("Part verte dépenses (%)", 0, 100, int(d["part_verte"]))
        d["valo_dechets"] = st.slider("Valorisation déchets (%)", 0, 100, int(d["valo_dechets"]))
        d["sobriete_fonciere"] = st.slider("Sobriété foncière (%)", 0, 100, int(d["sobriete_fonciere"]))

    with st.expander("Où trouver les données (Dépenses vertes, Déchets, Sobriété foncière) ?"):
        st.markdown(
            "- **Part des dépenses vertes :** Comptabilité analytique (`21x`, `60x`, `61x` dédiés rénovation/sobriété) ou annexe **Budget Vert (I4CE)** pour les collectivités.\n"
            "- **Valorisation des déchets :** Bilans prestataires collecte, **registre chronologique des déchets**, **Trackdéchets** ou **RPQS**.\n"
            "- **Sobriété foncière :** Ratio surfaces réhabilitées vs artificialisées neuves, ou **Portail national de l'artificialisation des sols** (Cerema)."
        )

# =============================================================================
# ONGLET 2
# =============================================================================
with t2:
    ges_evites_net = sum(x["ges_evites"] * (1.0 - x["prudence"] / 100.0) for x in d["decisions"])
    reste_neutralite = max(0.0, d["ges_t0"] - ges_evites_net)
    cout_neutralite = round(reste_neutralite * d["prix_comp"] / 1000.0, 1)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Émissions T0", f"{d['ges_t0']:.0f} t/an")
    m2.metric("GES évités nets", f"-{ges_evites_net:.1f} t/an")
    m3.metric("Reste neutralité", f"{reste_neutralite:.1f} t/an")
    m4.metric("Coût neutralité", f"{cout_neutralite:.1f} k€/an", f"à {d['prix_comp']:.0f} €/t")

    st.markdown("---")
    fam = st.selectbox("Type de décision (adapté au profil)", DECISIONS_PAR_PROFIL[d["profil"]])
    with st.form("ajout_dec"):
        nom_dec = st.text_input("Intitulé de la décision", value="" if "libre" in fam else fam)
        c1, c2, c3 = st.columns(3)
        capex = c1.number_input("CAPEX brut (k€)", min_value=0.0, value=0.0 if "libre" in fam else 150.0, step=10.0)
        aides = c1.number_input("Aides / CEE (k€)", min_value=0.0, value=0.0 if "libre" in fam else 45.0, step=10.0)
        opex = c2.number_input("Var. OPEX hors én. (k€/an, '-' = économie)", value=0.0 if "libre" in fam else -5.0, step=2.0)
        prudence = c2.slider("Prudence / effet rebond (%)", 0, 50, 0 if "libre" in fam else 10)
        ges = c3.number_input("GES évités bruts (t/an)", min_value=0.0, value=0.0 if "libre" in fam else 50.0, step=5.0)
        mwh = c3.number_input("Gain énergie (MWh/an)", min_value=0.0, value=0.0 if "libre" in fam else 120.0, step=10.0)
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
        b1, b2 = st.columns([1, 3])
        if b1.button("Supprimer la dernière"):
            d["decisions"].pop()
            st.rerun()
        if b2.button("Vider toutes les décisions"):
            d["decisions"] = []
            st.rerun()

    st.markdown("---")
    o1, o2 = st.columns(2)
    with o1:
        d["objectif_pct"] = st.slider("Objectif de réduction GES à l'horizon (%)", 0, 90, int(d["objectif_pct"]))
        d["prix_comp"] = st.number_input("Prix de référence compensation (€/tCO2e)", min_value=0.0, value=float(d["prix_comp"]), step=5.0)
        d["comp_active"] = st.checkbox("Activer la compensation dans la trajectoire", value=bool(d["comp_active"]))
    with o2:
        if d["comp_active"]:
            d["part_comp_pct"] = st.slider("Part du résiduel compensée (%)", 0, 100, int(d["part_comp_pct"]))
            d["comp_qualite"] = st.checkbox("Qualité, additionnalité & traçabilité vérifiées", value=bool(d["comp_qualite"]))

# =============================================================================
# ONGLET 3
# =============================================================================
with t3:
    st.subheader("Contrôle précis des normes, manquements & risques")
    choix_reg = ["Oui", "Partiel", "Non", "Non applicable"]
    lignes_reg = []
    red_flags = []
    vigilances = []
    nb_non, nb_part = 0, 0

    for k, meta in NORMES.items():
        st.markdown("---")
        rc1, rc2 = st.columns([2.2, 1.0])
        rc1.markdown(f"**{meta['label']}**")
        cur = d["normes_statut"].get(k, "Partiel")
        statut_val = rc2.selectbox(f"Statut {k}", choix_reg, index=choix_reg.index(cur) if cur in choix_reg else 1, label_visibility="collapsed")
        d["normes_statut"][k] = statut_val
        st.caption(f"Ce que recouvre cette norme : {meta['desc']}")

        manqs = []
        if statut_val in ("Partiel", "Non"):
            prev_m = d["normes_manquements"].get(k, [])
            manqs = st.multiselect(
                "Préciser ce qui n'est pas fait :",
                options=meta["manquements"],
                default=[m for m in prev_m if m in meta["manquements"]],
                key=f"m_{k}",
            )
            d["normes_manquements"][k] = manqs
            rk1, rk2, rk3 = st.columns(3)
            rk1.error(f"**Juridique :** {meta['juridique']}")
            rk2.warning(f"**Économique :** {meta['economique']}")
            rk3.info(f"**Environnemental :** {meta['environnemental']}")
        else:
            d["normes_manquements"][k] = []

        if statut_val == "Non":
            nb_non += 1
            red_flags.append(f"Non-conformité : {meta['label']}")
        elif statut_val == "Partiel":
            nb_part += 1
            vigilances.append(f"Conformité partielle : {meta['label']}")

        lignes_reg.append({
            "Norme": meta["label"],
            "Statut": statut_val,
            "Manquements": " ; ".join(manqs) if manqs else "-",
            "Risque juridique": meta["juridique"] if statut_val in ("Partiel", "Non") else "Maîtrisé / Sans objet",
        })

    st.markdown("---")
    st.dataframe(pd.DataFrame(lignes_reg), use_container_width=True)

# =============================================================================
# ONGLET 4
# =============================================================================
with t4:
    st.subheader("Financement de l'investissement (Emprunt vs Autofinancement)")
    f1, f2, f3 = st.columns(3)
    d["part_emprunt"] = f1.slider("Part CAPEX net financée par emprunt (%)", 0, 100, int(d["part_emprunt"]), 5)
    d["duree_emprunt"] = f2.number_input("Durée de l'emprunt (années)", 1, 25, int(d["duree_emprunt"]), 1)
    d["taux_emprunt"] = f3.number_input("Taux d'intérêt annuel (%)", 0.0, 12.0, float(d["taux_emprunt"]), 0.25)

    # --- CALCULS CONSOLIDÉS ---
    capex_brut = sum(x["capex_brut"] for x in d["decisions"])
    aides_tot = sum(min(x["capex_brut"], x["aides"]) for x in d["decisions"])
    capex_net = round(capex_brut - aides_tot, 1)
    emprunt_ke = round(capex_net * d["part_emprunt"] / 100.0, 1)
    apport_ke = round(capex_net - emprunt_ke, 1)
    annuite_ke = calculer_annuite(emprunt_ke, d["taux_emprunt"], int(d["duree_emprunt"]))

    ges_evites = round(sum(x["ges_evites"] * (1.0 - x["prudence"] / 100.0) for x in d["decisions"]), 1)
    gain_mwh = round(sum(x["gain_mwh"] * (1.0 - x["prudence"] / 100.0) for x in d["decisions"]), 1)
    opex_hors_en = round(sum(x["opex_var"] for x in d["decisions"]), 1)
    eco_en_ke = round(gain_mwh * d["prix_mwh"] / 1000.0, 1)
    opex_total_var = round(opex_hors_en - eco_en_ke, 1)  # négatif = économie nette

    red_reelle_pct = round(ges_evites / d["ges_t0"] * 100.0, 1) if d["ges_t0"] > 0 else 0.0
    var_retro_pct = round((d["ges_n1"] - d["ges_n3"]) / d["ges_n3"] * 100.0, 1) if d["ges_n3"] > 0 else 0.0

    # --- NOTATION & DÉCOMPOSITION ---
    if d["dette_thermique"] > 800 and d["part_verte"] < 40:
        red_flags.append("Dette thermique lourde sans part verte suffisante (< 40 %).")
    if red_reelle_pct + 2.0 < d["objectif_pct"]:
        vigilances.append(f"Réduction réelle ({red_reelle_pct} %) sous l'objectif ({d['objectif_pct']} %).")
    if d["comp_active"] and not d["comp_qualite"]:
        red_flags.append("Compensation sans critères de qualité validés.")
    if d["comp_active"] and d["part_comp_pct"] > 25 and red_reelle_pct < 15:
        red_flags.append("Recours excessif à la compensation avec faible réduction à la source.")

    axe_carbone_t0 = max(25.0, min(85.0, 52.0 - var_retro_pct * 0.6))
    axe_carbone_proj = max(25.0, min(95.0, axe_carbone_t0 + red_reelle_pct * 0.9))

    axe_energie_t0 = max(25.0, min(85.0, 58.0 + d["part_verte"] * 0.25 - (12.0 if d["dette_thermique"] > 1500 else (6.0 if d["dette_thermique"] > 600 else 0.0))))
    gain_e_pct = (gain_mwh / d["energie_t0"] * 100.0) if d["energie_t0"] > 0 else 0.0
    axe_energie_proj = max(25.0, min(95.0, axe_energie_t0 + gain_e_pct * 0.85))

    axe_ress_t0 = max(25.0, min(90.0, 0.5 * d["valo_dechets"] + 0.35 * d["sobriete_fonciere"] + 10.0))
    axe_ress_proj = min(95.0, axe_ress_t0 + (8.0 if len(d["decisions"]) > 0 else 0.0))

    axe_normes_t0 = max(20.0, 90.0 - nb_non * 20.0 - nb_part * 8.0)
    axe_normes_proj = min(95.0, axe_normes_t0 + (6.0 if len(d["decisions"]) > 0 and nb_non == 0 else 0.0))

    score_brut = round(min(94.0, max(35.0, (axe_carbone_proj + axe_energie_proj + axe_ress_proj + axe_normes_proj) / 4.0 + 4.0)), 1)
    ret_rf = round(len(red_flags) * 9.0, 1)
    ret_vig = round(min(12.0, len(vigilances) * 2.0), 1)
    ret_prv = 0.0 if d["preuves_ok"] else 8.0
    score_pondere = round(max(0.0, min(100.0, score_brut - ret_rf - ret_vig - ret_prv)), 1)
    ecart = round(score_pondere - SEUIL_POSITIF, 1)

    if score_pondere >= SEUIL_POSITIF and len(red_flags) == 0 and d["preuves_ok"] and len(vigilances) <= 1:
        avis_statut = "Positif"
    elif score_pondere >= SEUIL_POSITIF and len(red_flags) == 0 and d["preuves_ok"]:
        avis_statut = "Positif sous condition"
    elif score_pondere >= 45.0:
        avis_statut = "Vigilance / À renforcer"
    else:
        avis_statut = "Défavorable / À revoir"

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Note globale pondérée", f"{score_pondere:.1f} / 100", f"{ecart:+.1f} vs 65")
    k2.metric("Avis expert (amont comité)", avis_statut)
    k3.metric("CAPEX net / Annuité emprunt", f"{capex_net:.0f} k€", f"{annuite_ke:.1f} k€/an sur {d['duree_emprunt']} ans")
    k4.metric("Red Flags", str(len(red_flags)))

    with st.expander("Comprendre la décomposition détaillée de la note / 100", expanded=True):
        dc1, dc2 = st.columns([1.1, 1.0])
        df_axes = pd.DataFrame([
            {"Axe": "Carbone & Trajectoire", "T0 (/100)": round(axe_carbone_t0, 1), "Projeté (/100)": round(axe_carbone_proj, 1)},
            {"Axe": "Énergie & Bâti", "T0 (/100)": round(axe_energie_t0, 1), "Projeté (/100)": round(axe_energie_proj, 1)},
            {"Axe": "Ressources & Déchets", "T0 (/100)": round(axe_ress_t0, 1), "Projeté (/100)": round(axe_ress_proj, 1)},
            {"Axe": "Conformité normes", "T0 (/100)": round(axe_normes_t0, 1), "Projeté (/100)": round(axe_normes_proj, 1)},
        ])
        dc1.markdown("**1. Progression des 4 axes (T0 -> Projeté)**")
        dc1.dataframe(df_axes, use_container_width=True)

        df_pass = pd.DataFrame([
            {"Étape": "Base environnementale projetée (moyenne 4 axes + 4 pt)", "Points": f"{score_brut:.1f}"},
            {"Étape": f"Retenue Red Flags ({len(red_flags)} x -9 pt)", "Points": f"-{ret_rf:.1f}"},
            {"Étape": f"Retenue Vigilances ({len(vigilances)} x -2 pt, max -12)", "Points": f"-{ret_vig:.1f}"},
            {"Étape": "Retenue Preuves non validées (-8 pt)", "Points": f"-{ret_prv:.1f}"},
            {"Étape": "NOTE GLOBALE PONDÉRÉE FINALE", "Points": f"{score_pondere:.1f} / 100"},
        ])
        dc2.markdown("**2. Passage à la note pondérée**")
        dc2.dataframe(df_pass, use_container_width=True)

    # --- TRAJECTOIRE ANNUELLE (CARBONE + ÉCONOMIQUE) ---
    rows = []
    ges_n2 = round((d["ges_n3"] + d["ges_n1"]) / 2.0, 1)
    for per, val in [("N-3", d["ges_n3"]), ("N-2", ges_n2), ("N-1", d["ges_n1"]), ("T0", d["ges_t0"])]:
        rows.append({
            "Période": per,
            "Tendanciel (tCO2e)": round(val, 1),
            "Avec décisions (tCO2e)": round(val, 1),
            "Résiduel final (tCO2e)": round(val, 1),
            "Objectif cible (tCO2e)": round(d["ges_t0"], 1),
            "Apport + Emprunt (k€)": 0.0,
            "Économies / Coûts (k€)": 0.0,
            "Trésorerie cumulée (k€)": 0.0,
        })

    solde = 0.0
    horizon = int(d["horizon"])
    cible_fin = max(0.0, d["ges_t0"] * (1.0 - d["objectif_pct"] / 100.0))
    ramp = min(2, horizon)
    for y in range(1, horizon + 1):
        frac = min(1.0, y / float(ramp)) if d["decisions"] else 0.0
        g_dec = round(max(0.0, d["ges_t0"] - ges_evites * frac), 1)
        comp_y = round(g_dec * d["part_comp_pct"] / 100.0, 1) if d["comp_active"] else 0.0
        g_res = round(max(0.0, g_dec - comp_y), 1)
        g_obj = round(d["ges_t0"] - (d["ges_t0"] - cible_fin) * (y / float(horizon)), 1)

        sortie_inv = round((apport_ke if y == 1 else 0.0) + (annuite_ke if y <= int(d["duree_emprunt"]) else 0.0), 1)
        cout_comp_y = round(comp_y * d["prix_comp"] / 1000.0, 1) if d["comp_active"] else 0.0
        flux_exp = round(-opex_total_var * frac - cout_comp_y, 1)
        solde = round(solde - sortie_inv + flux_exp, 1)

        rows.append({
            "Période": f"T+{y}",
            "Tendanciel (tCO2e)": round(d["ges_t0"], 1),
            "Avec décisions (tCO2e)": g_dec,
            "Résiduel final (tCO2e)": g_res,
            "Objectif cible (tCO2e)": g_obj,
            "Apport + Emprunt (k€)": sortie_inv,
            "Économies / Coûts (k€)": flux_exp,
            "Trésorerie cumulée (k€)": solde,
        })

    df_traj = pd.DataFrame(rows)
    df_traj_idx = df_traj.set_index("Période")

    st.markdown("---")
    g1, g2 = st.columns(2)
    with g1:
        st.subheader("Trajectoire Carbone (tCO2e / an)")
        cols_c = ["Tendanciel (tCO2e)", "Avec décisions (tCO2e)", "Objectif cible (tCO2e)"]
        if d["comp_active"]:
            cols_c.append("Résiduel final (tCO2e)")
        st.line_chart(df_traj_idx[cols_c])
    with g2:
        st.subheader("Trajectoire Économique (k€)")
        st.line_chart(df_traj_idx[["Trésorerie cumulée (k€)", "Économies / Coûts (k€)", "Apport + Emprunt (k€)"]])

    with st.expander("Voir le tableau chiffré année par année"):
        st.dataframe(df_traj, use_container_width=True)

    st.markdown("---")
    st.subheader("Red Flags, Vigilances & Avis expert")
    if red_flags:
        for rf in red_flags:
            st.error(f"Red Flag : {rf}")
    else:
        st.success("Aucun Red Flag détecté.")
    for vg in vigilances:
        st.warning(f"Vigilance : {vg}")

    avis_auto = (
        f"ARCHÉTYPE VERT — AVIS EXPERT ({d['nom']})\n"
        f"Profil : {d['profil']} | Note pondérée : {score_pondere:.1f}/100 | Avis : {avis_statut}\n"
        f"Émissions T0 : {d['ges_t0']:.0f} t/an | GES évités nets : {ges_evites:.1f} t/an (-{red_reelle_pct:.1f} %)\n"
        f"CAPEX net : {capex_net:.0f} k€ (Emprunt : {emprunt_ke:.0f} k€, Annuité : {annuite_ke:.1f} k€/an) | Solde cumulé T+{horizon} : {solde:+.1f} k€"
    )
    if not d["avis_libre"]:
        d["avis_libre"] = avis_auto
    d["avis_libre"] = st.text_area("Avis expert modifiable (en amont du comité)", value=d["avis_libre"], height=160)

    ex1, ex2 = st.columns(2)
    ex1.download_button("Télécharger l'avis (.md)", data=d["avis_libre"].encode("utf-8"), file_name="avis_archetype_vert.md", mime="text/markdown")

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_traj.to_excel(writer, sheet_name="Trajectoire", index=False)
        pd.DataFrame(lignes_reg).to_excel(writer, sheet_name="Normes", index=False)
    buf.seek(0)
    ex2.download_button("Exporter Excel (.xlsx)", data=buf.getvalue(), file_name="archetype_vert.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
