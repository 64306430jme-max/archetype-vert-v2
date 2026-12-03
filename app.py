import html
import io
import math
import os
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

try:
    from supabase import create_client
except Exception:
    create_client = None


st.set_page_config(page_title="Archétype Vert — Trajectoire & Normes", layout="wide")

NOM_SOLUTION = "Archétype Vert"
SIGNATURE_SOLUTION = "Mesurer la trajectoire environnementale. Éclairer les arbitrages, normes et compensations."
MENTION_IDENTITE = (
    "Archétype Vert — Audit environnemental rétrospectif, à date & prospectif "
    "(Collectivités, Entreprises & ESS / Associations) • Avis expert en amont du comité."
)
SEUIL_POSITIF = 65.0

PROFILS_ENTITE: Dict[str, Dict[str, str]] = {
    "Entreprise (PME / ETI)": {
        "code_naf_type": "25.11Z",
        "leviers_fin": "CEE, Aides ADEME / Régions, Prêts verts Bpifrance / bancaires, éco-bonifications",
        "cadre_type": "Taxonomie UE / DNSH, CSRD / VSME, Décret tertiaire, Audit/SME énergie, BACS",
    },
    "Collectivité territoriale": {
        "code_naf_type": "84.11Z",
        "leviers_fin": "Fonds Vert, ADEME, CEE, Prêts verts Banque des Territoires, Budget Vert I4CE",
        "cadre_type": "SPASER / Budget Vert (I4CE), ZAN, Décret tertiaire (OPERAT), Décret BACS, Taxonomie / DNSH",
    },
    "Structure ESS / Association": {
        "code_naf_type": "88.99B",
        "leviers_fin": "Fonds Vert / ADEME, CEE, Quasi-fonds propres à impact / CDC, mécénat & aides territoriales",
        "cadre_type": "Critères ESUS, ODD prioritaires, Taxonomie / DNSH, Décret tertiaire & sobriété bâti",
    },
}

DECISIONS_PAR_PROFIL: Dict[str, List[str]] = {
    "Entreprise (PME / ETI)": [
        "Bâti, ouvertures & isolation (paramétrique m²)",
        "Parc de véhicules & flotte (paramétrique flotte)",
        "Télétravail & organisation (paramétrique salariés)",
        "Procédés, équipements énergétiques & GTB (paramétrique MWh)",
        "Achats bas-carbone, matières & circularité (paramétrique achats)",
        "Autre décision (saisie libre)",
    ],
    "Collectivité territoriale": [
        "Rénovation énergétique patrimoine public / écoles (paramétrique m²)",
        "Éclairage public LED & pilotage énergie (paramétrique MWh)",
        "Mobilité douce / pistes cyclables / transports (forfait ajustable)",
        "Renouvellement flotte municipale / technique (paramétrique flotte)",
        "Restauration collective & achats durables (paramétrique achats)",
        "Sobriété foncière / ZAN / réhabilitation friches (forfait ajustable)",
        "Autre décision (saisie libre)",
    ],
    "Structure ESS / Association": [
        "Sobriété & rénovation des locaux / tiers-lieu (paramétrique m²)",
        "Mobilité salariés, bénévoles & livraisons (paramétrique flotte)",
        "Télétravail & mutualisation des espaces (paramétrique salariés)",
        "Filières réemploi, achats responsables & déchets (paramétrique achats)",
        "Équipements sobres & numérique responsable (paramétrique MWh)",
        "Autre décision (saisie libre)",
    ],
}

PCG_MAPPING_GES: List[Tuple[Tuple[str, ...], str, float]] = [
    (("6061",), "Énergie, eau & carburants (6061)", 1450.0),
    (("601", "602"), "Achats matières premières & fournitures (601/602)", 480.0),
    (("604", "611"), "Sous-traitance & prestations de services (604/611)", 220.0),
    (("624",), "Transports de biens / fret (624)", 950.0),
    (("625",), "Déplacements, missions & réceptions (625)", 650.0),
    (("6063", "6064", "615"), "Entretien, petit équipement & fournitures (6063/6064/615)", 310.0),
    (("21",), "Immobilisations corporelles / travaux / matériel (21x)", 380.0),
]

NORMES: Dict[str, Dict[str, Any]] = {
    "reg_decret_tertiaire": {
        "label": "Décret Tertiaire / OPERAT (bâtiments >= 1 000 m²)",
        "desc": "Impose aux bâtiments tertiaires publics/privés >= 1 000 m² de réduire leur consommation d'énergie finale (-40 % en 2030, -50 % en 2040, -60 % en 2050) et de déclarer chaque année leurs données sur OPERAT (ADEME).",
        "manquements": [
            "Déclaration annuelle sur la plateforme OPERAT non effectuée",
            "Année de référence et niveau de consommation cible non définis",
            "Absence de plan d'action chiffré vers -40 % (2030)",
        ],
        "juridique": "Mise en demeure (3 mois), amende jusqu'à 7 500 € par bâtiment et publication publique (name & shame).",
        "economique": "Dérive des charges d'énergie, perte d'aides publiques (CEE bonifiés, Fonds Vert), décote patrimoniale.",
        "environnemental": "Maintien d'une forte intensité énergétique du bâti et retard sur la trajectoire SNBC.",
    },
    "reg_audit_sme_energie": {
        "label": "Audit énergétique réglementaire / SME (ISO 50001)",
        "desc": "Obligation tous les 4 ans pour les entreprises dépassant les seuils (> 250 salariés ou > 50 M€ CA), sauf certification ISO 50001, afin d'identifier les gisements d'économies d'énergie.",
        "manquements": [
            "Audit énergétique réglementaire non réalisé ou expiré (> 4 ans)",
            "Périmètre couvert inférieur à 80 % de la facture énergétique",
            "Absence de suivi des recommandations de l'audit",
        ],
        "juridique": "Sanction administrative jusqu'à 2 % du CA HT (4 % en cas de récidive) selon le Code de l'énergie.",
        "economique": "Gisements d'économies rapides (10 à 20 %) non exploités et exposition accrue aux tarifs.",
        "environnemental": "Surconsommations invisibles sur les procédés, auxiliaires et usages thermiques.",
    },
    "reg_decret_bacs": {
        "label": "Décret BACS (pilotage & régulation CVC / GTB)",
        "desc": "Impose une Gestion Technique du Bâtiment (GTB classe A/B) pour piloter chauffage/clim/ventilation sur les systèmes > 290 kW (2025) et > 70 kW (2027), sauf ROI > 10 ans justifié.",
        "manquements": [
            "Système de pilotage GTB classe A/B absent sur équipements concernés",
            "Absence d'inspection périodique ou de suivi des dérives de régulation",
            "Pas d'étude justifiant une dérogation (ROI > 10 ans)",
        ],
        "juridique": "Non-conformité réglementaire lors des contrôles et fragilité juridique bailleur/preneur.",
        "economique": "Perte de 15 à 25 % d'économies d'exploitation sur le CVC et surcoûts de maintenance.",
        "environnemental": "Fonctionnement inutile des équipements CVC hors plages d'occupation.",
    },
    "reg_taxonomie_dnsh": {
        "label": "Taxonomie européenne & principe DNSH",
        "desc": "Classification européenne des activités durables. Le principe DNSH (« Do No Significant Harm ») vérifie qu'un projet bas-carbone ne dégrade pas l'eau, la biodiversité, la circularité ou la pollution.",
        "manquements": [
            "Critères d'alignement technique non documentés pour les investissements",
            "Principe DNSH (eau, biodiversité, déchets, pollution) non vérifié",
            "Absence de preuves fournisseurs / fiches techniques",
        ],
        "juridique": "Requalification possible d'allégations environnementales (risque greenwashing / directive EmpCo).",
        "economique": "Accès dégradé aux financements verts (prêts bonifiés Bpifrance/CDC, banques, subventions).",
        "environnemental": "Risque de transfert de pollution vers d'autres ressources.",
    },
    "reg_cadre_specifique": {
        "label": "Cadre profil (Budget Vert I4CE/SPASER, CSRD/VSME ou ESUS/ODD)",
        "desc": "Référentiel propre au statut : Annexe Budget Vert (> 3 500 hab.) et SPASER pour les collectivités ; CSRD ou standard PME (VSME) pour les entreprises ; agrément ESUS et ODD pour l'ESS.",
        "manquements": [
            "Annexe Budget Vert / SPASER ou reporting extra-financier (CSRD/VSME) non structuré",
            "Absence d'indicateurs de suivi partagés en gouvernance / comité",
            "Données environnementales non reliées au budget ou aux achats",
        ],
        "juridique": "Défaut d'annexe obligatoire (collectivités > 3 500 hab. pour le Budget Vert / seuils CSRD).",
        "economique": "Perte de compétitivité dans les appels d'offres intégrant des critères RSE/carbone.",
        "environnemental": "Pilotage déconnecté des arbitrages financiers réels.",
    },
}


# =============================================================================
# CONNEXION SUPABASE & SANITIZATION
# =============================================================================
def get_secret_or_env(key: str) -> str:
    try:
        if key in st.secrets and st.secrets[key]:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return os.environ.get(key, "").strip()


@st.cache_resource
def init_supabase_client() -> Optional[Any]:
    url = get_secret_or_env("SUPABASE_URL")
    key = get_secret_or_env("SUPABASE_KEY")
    if not url or not key or create_client is None:
        return None
    try:
        return create_client(url, key)
    except Exception:
        return None


def normalize_profil(profil: str) -> str:
    if profil in PROFILS_ENTITE:
        return profil
    if "ESS" in str(profil) or "Assoc" in str(profil):
        return "Structure ESS / Association"
    if "Collect" in str(profil):
        return "Collectivité territoriale"
    return "Entreprise (PME / ETI)"


def sanitize_dossier(raw: Dict[str, Any], idx: int = 1) -> Dict[str, Any]:
    d = dict(raw) if isinstance(raw, dict) else {}
    d["id"] = str(d.get("id", f"vert-{idx}"))
    d["nom_cible"] = str(d.get("nom_cible", d.get("nom", f"Dossier {idx}")))
    d["profil_entite"] = normalize_profil(str(d.get("profil_entite", d.get("profil", "Entreprise (PME / ETI)"))))
    p_info = PROFILS_ENTITE[d["profil_entite"]]
    d.setdefault("code_postal", "35000")
    d.setdefault("code_naf", p_info["code_naf_type"])
    d.setdefault("methode_saisie", "3. Estimation à partir des factures / données d'activité")
    d.setdefault("ges_retro_n3_t", 1000.0)
    d.setdefault("ges_retro_n1_t", 950.0)
    d.setdefault("taux_evol_activite_pct", 0.0)
    d.setdefault("est_elec_mwh", 500.0)
    d.setdefault("est_gaz_mwh", 500.0)
    d.setdefault("est_carburant_l", 15000.0)
    d.setdefault("est_achats_ke", 600.0)
    d.setdefault("fe_elec_kg_mwh", 55.0)
    d.setdefault("fe_gaz_kg_mwh", 227.0)
    d.setdefault("fe_carburant_kg_l", 2.7)
    d.setdefault("fe_achats_kg_ke", 280.0)
    d.setdefault("ges_brut_t0_t", 900.0)
    d.setdefault("energie_t0_mwh", 1800.0)
    d.setdefault("prix_energie_eur_mwh", 130.0)
    d.setdefault("part_verte_depenses_pct", 45.0)
    d.setdefault("dette_thermique_ke", 500.0)
    d.setdefault("taux_valorisation_dechets_pct", 60.0)
    d.setdefault("sobriete_fonciere_pct", 75.0)
    d.setdefault("preuves_validees", False)
    d.setdefault("horizon_ans", 7)
    d.setdefault("part_emprunt_pct", 70.0)
    d.setdefault("duree_emprunt_ans", 7)
    d.setdefault("taux_emprunt_pct", 3.5)
    if not isinstance(d.get("decisions_liste"), list):
        d["decisions_liste"] = []
    d.setdefault("objectif_reduction_ges_pct", 30.0)
    d.setdefault("compensation_active", False)
    d.setdefault("part_compensee_objectif_pct", 0.0)
    d.setdefault("cout_compensation_eur_t", 45.0)
    d.setdefault("qualite_compensation_ok", True)
    for k_reg in NORMES:
        d.setdefault(k_reg, "Partiel")
    if not isinstance(d.get("reg_manquements"), dict):
        d["reg_manquements"] = {}
    d.setdefault("diagnostic_editable", "")
    d.setdefault("recommandations_editables", "")
    d.setdefault("avis_editable", "")
    return d


def default_dossiers_vert() -> List[Dict[str, Any]]:
    raw_list = [
        {
            "id": "vert-pme-sans-bilan",
            "nom_cible": "SAS Armor Matériaux & Énergie",
            "profil_entite": "Entreprise (PME / ETI)",
            "code_postal": "22000",
            "code_naf": "25.11Z",
            "methode_saisie": "3. Estimation à partir des factures / données d'activité",
            "ges_retro_n3_t": 680.0,
            "ges_retro_n1_t": 635.0,
            "taux_evol_activite_pct": 4.0,
            "est_elec_mwh": 650.0,
            "est_gaz_mwh": 700.0,
            "est_carburant_l": 35000.0,
            "est_achats_ke": 1200.0,
            "ges_brut_t0_t": 612.0,
            "energie_t0_mwh": 1350.0,
            "prix_energie_eur_mwh": 125.0,
            "part_verte_depenses_pct": 42.0,
            "dette_thermique_ke": 480.0,
            "taux_valorisation_dechets_pct": 68.0,
            "sobriete_fonciere_pct": 80.0,
            "preuves_validees": False,
            "horizon_ans": 7,
            "part_emprunt_pct": 70.0,
            "duree_emprunt_ans": 7,
            "taux_emprunt_pct": 3.5,
            "decisions_liste": [
                {
                    "nom": "Isolation & ouvertures atelier (1 200 m², chauffage gaz)",
                    "type_decision": "Bâti, ouvertures & isolation (paramétrique m²)",
                    "capex_brut_ke": 240.0,
                    "cofinancements_verts_ke": 80.0,
                    "opex_annuel_var_ke": -4.0,
                    "ges_evites_projet_t": 95.0,
                    "gain_energie_mwh": 240.0,
                    "effet_rebond_pct": 10.0,
                    "note": "Estimation paramétrique sur 1 200 m² chauffés au gaz.",
                },
                {
                    "nom": "Télétravail 2j/semaine (25 salariés, 30 km A/R)",
                    "type_decision": "Télétravail & organisation (paramétrique salariés)",
                    "capex_brut_ke": 15.0,
                    "cofinancements_verts_ke": 0.0,
                    "opex_annuel_var_ke": -6.0,
                    "ges_evites_projet_t": 29.0,
                    "gain_energie_mwh": 20.0,
                    "effet_rebond_pct": 20.0,
                    "note": "Baisse trajets domicile-travail avec prudence effet rebond 20 %.",
                },
            ],
            "objectif_reduction_ges_pct": 30.0,
            "reg_decret_bacs": "Non applicable",
            "reg_manquements": {
                "reg_decret_tertiaire": ["Absence de plan d'action chiffré vers -40 % (2030)"],
                "reg_audit_sme_energie": ["Absence de suivi des recommandations de l'audit"],
            },
        },
        {
            "id": "vert-coll-mobilite",
            "nom_cible": "Agglomération — Arbitrage Mobilité & Transition",
            "profil_entite": "Collectivité territoriale",
            "code_postal": "35000",
            "code_naf": "84.11Z",
            "methode_saisie": "1. Bilan GES existant (diagnostiqueur)",
            "ges_retro_n3_t": 14200.0,
            "ges_retro_n1_t": 13550.0,
            "taux_evol_activite_pct": -2.0,
            "ges_brut_t0_t": 13200.0,
            "energie_t0_mwh": 26200.0,
            "prix_energie_eur_mwh": 135.0,
            "part_verte_depenses_pct": 48.0,
            "dette_thermique_ke": 3200.0,
            "taux_valorisation_dechets_pct": 58.0,
            "sobriete_fonciere_pct": 70.0,
            "preuves_validees": True,
            "horizon_ans": 10,
            "part_emprunt_pct": 80.0,
            "duree_emprunt_ans": 15,
            "taux_emprunt_pct": 3.2,
            "decisions_liste": [
                {
                    "nom": "Réseau structurant de pistes cyclables & renouvellement flotte",
                    "type_decision": "Mobilité douce / pistes cyclables / transports (forfait ajustable)",
                    "capex_brut_ke": 4800.0,
                    "cofinancements_verts_ke": 1900.0,
                    "opex_annuel_var_ke": -80.0,
                    "ges_evites_projet_t": 2400.0,
                    "gain_energie_mwh": 1800.0,
                    "effet_rebond_pct": 15.0,
                    "note": "Report modal progressif et baisse carburants flotte municipale.",
                }
            ],
            "objectif_reduction_ges_pct": 30.0,
            "compensation_active": True,
            "part_compensee_objectif_pct": 15.0,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Oui",
            "reg_decret_bacs": "Partiel",
            "reg_taxonomie_dnsh": "Oui",
            "reg_cadre_specifique": "Oui",
            "reg_manquements": {
                "reg_decret_bacs": ["Absence d'inspection périodique ou de suivi des dérives de régulation"],
            },
        },
        {
            "id": "vert-ess-diagnostic",
            "nom_cible": "SCIC Tiers-Lieu & Réemploi Solidaire",
            "profil_entite": "Structure ESS / Association",
            "code_postal": "44000",
            "code_naf": "68.20B",
            "methode_saisie": "2. Import des comptes (CSV / Excel / FEC)",
            "ges_retro_n3_t": 480.0,
            "ges_retro_n1_t": 440.0,
            "ges_brut_t0_t": 420.0,
            "energie_t0_mwh": 840.0,
            "prix_energie_eur_mwh": 140.0,
            "part_verte_depenses_pct": 72.0,
            "dette_thermique_ke": 680.0,
            "taux_valorisation_dechets_pct": 82.0,
            "sobriete_fonciere_pct": 95.0,
            "preuves_validees": True,
            "horizon_ans": 5,
            "objectif_reduction_ges_pct": 25.0,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Non applicable",
            "reg_decret_bacs": "Partiel",
            "reg_taxonomie_dnsh": "Oui",
            "reg_cadre_specifique": "Oui",
        },
    ]
    return [sanitize_dossier(x, i + 1) for i, x in enumerate(raw_list)]


def load_vert_from_supabase(client: Any) -> Optional[List[Dict[str, Any]]]:
    if client is None:
        return None
    try:
        resp = client.table("archetype_vert").select("*").execute()
        rows = getattr(resp, "data", None)
        if not rows:
            return None
        dossiers: List[Dict[str, Any]] = []
        for idx, r in enumerate(rows):
            p = r.get("payload")
            if isinstance(p, dict) and (p.get("nom_cible") or p.get("nom")):
                p["id"] = str(r.get("id", p.get("id", f"v-{idx+1}")))
                dossiers.append(sanitize_dossier(p, idx + 1))
        return dossiers if dossiers else None
    except Exception:
        return None


def save_vert_to_supabase(client: Any, dossier: Dict[str, Any], bilan: Dict[str, Any]) -> bool:
    if client is None:
        return False
    row = {
        "nom_cible": dossier["nom_cible"],
        "profil_entite": dossier["profil_entite"],
        "code_naf": dossier["code_naf"],
        "score_pondere": bilan["score_pondere"],
        "statut_evaluation": bilan["statut"],
        "payload": dossier,
        "avis_retenu": bilan["avis_retenu"],
        "updated_at": datetime.utcnow().isoformat(),
    }
    try:
        client.table("archetype_vert").upsert(row, on_conflict="nom_cible").execute()
        return True
    except Exception:
        return False


# =============================================================================
# MOTEUR DE CALCULS, NOTATION & EXPORTS
# =============================================================================
def calculer_annuite_emprunt(capital_ke: float, taux_pct: float, duree_ans: int) -> float:
    if capital_ke <= 0 or duree_ans <= 0:
        return 0.0
    r = max(0.0, taux_pct) / 100.0
    if r == 0.0:
        return round(capital_ke / float(duree_ans), 1)
    return round(capital_ke * (r / (1.0 - (1.0 + r) ** (-duree_ans))), 1)


def estimer_ges_activite(dossier: Dict[str, Any]) -> float:
    ges_kg = (
        max(0.0, float(dossier.get("est_elec_mwh", 0.0))) * max(0.0, float(dossier.get("fe_elec_kg_mwh", 55.0)))
        + max(0.0, float(dossier.get("est_gaz_mwh", 0.0))) * max(0.0, float(dossier.get("fe_gaz_kg_mwh", 227.0)))
        + max(0.0, float(dossier.get("est_carburant_l", 0.0))) * max(0.0, float(dossier.get("fe_carburant_kg_l", 2.7)))
        + max(0.0, float(dossier.get("est_achats_ke", 0.0))) * max(0.0, float(dossier.get("fe_achats_kg_ke", 280.0)))
    )
    return round(ges_kg / 1000.0, 1)


def analyser_fichier_comptable(uploaded_file: Any) -> Tuple[Optional[pd.DataFrame], float, str]:
    try:
        name = str(uploaded_file.name).lower()
        if name.endswith(".xlsx") or name.endswith(".xls"):
            df = pd.read_excel(uploaded_file)
        else:
            raw = uploaded_file.getvalue().decode("utf-8", errors="replace")
            df = pd.read_csv(io.StringIO(raw), sep=None, engine="python")
    except Exception as exc:
        return None, 0.0, f"Impossible de lire le fichier ({exc})."

    if df.empty:
        return None, 0.0, "Le fichier importé est vide."

    col_compte, col_montant = None, None
    for c in df.columns:
        cl = str(c).strip().lower()
        if col_compte is None and any(k in cl for k in ("comptenum", "compte", "racine", "pcg", "numero")):
            col_compte = c
        if col_montant is None and any(k in cl for k in ("debit", "montant", "solde", "charge", "depense", "valeur", "ht")):
            col_montant = c

    if col_compte is None or col_montant is None:
        return None, 0.0, "Colonnes 'Compte' (ou 'CompteNum') et 'Montant' (ou 'Debit'/'Solde') introuvables."

    work = df[[col_compte, col_montant]].copy()
    work["compte_str"] = work[col_compte].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    work["montant_num"] = pd.to_numeric(
        work[col_montant].astype(str).str.replace(" ", "", regex=False).str.replace("\u00a0", "", regex=False).str.replace(",", ".", regex=False),
        errors="coerce",
    ).fillna(0.0).abs()

    lignes_res: List[Dict[str, Any]] = []
    total_ges_t = 0.0
    for prefixes, libelle, fe_kg_ke in PCG_MAPPING_GES:
        mask = work["compte_str"].apply(lambda x: any(x.startswith(p) for p in prefixes))
        montant_eur = float(work.loc[mask, "montant_num"].sum())
        if montant_eur > 0:
            montant_ke = round(montant_eur / 1000.0, 1)
            ges_t = round((montant_ke * fe_kg_ke) / 1000.0, 1)
            total_ges_t += ges_t
            lignes_res.append({
                "Poste comptable (PCG)": libelle,
                "Montant détecté (k€)": montant_ke,
                "Ratio indicatif (kgCO2e/k€)": fe_kg_ke,
                "GES estimés (tCO2e)": ges_t,
            })

    if not lignes_res:
        return None, 0.0, "Aucune racine de charge/investissement reconnue (601, 602, 604, 6061, 611, 615, 624, 625, 21x)."
    return pd.DataFrame(lignes_res), round(total_ges_t, 1), ""


def evaluer_dossier(dossier: Dict[str, Any]) -> Dict[str, Any]:
    ges_n3 = max(0.0, float(dossier.get("ges_retro_n3_t", 0.0)))
    ges_n1 = max(0.0, float(dossier.get("ges_retro_n1_t", 0.0)))
    var_retro_pct = round(((ges_n1 - ges_n3) / ges_n3) * 100.0, 1) if ges_n3 > 0 else 0.0

    ges_t0 = max(0.0, float(dossier.get("ges_brut_t0_t", 0.0)))
    energie_t0 = max(0.0, float(dossier.get("energie_t0_mwh", 0.0)))
    prix_mwh = max(0.0, float(dossier.get("prix_energie_eur_mwh", 130.0)))
    facture_t0_ke = round((energie_t0 * prix_mwh) / 1000.0, 1)

    horizon = max(1, int(dossier.get("horizon_ans", 7)))
    liste_dec = dossier.get("decisions_liste", [])

    capex_brut = sum(max(0.0, float(x.get("capex_brut_ke", 0.0))) for x in liste_dec)
    cofin = sum(min(max(0.0, float(x.get("capex_brut_ke", 0.0))), max(0.0, float(x.get("cofinancements_verts_ke", 0.0)))) for x in liste_dec)
    capex_net = round(capex_brut - cofin, 1)

    ges_evites = round(sum(float(x.get("ges_evites_projet_t", 0.0)) * (1.0 - min(80.0, max(0.0, float(x.get("effet_rebond_pct", 0.0)))) / 100.0) for x in liste_dec), 1)
    gain_mwh = round(sum(float(x.get("gain_energie_mwh", 0.0)) * (1.0 - min(80.0, max(0.0, float(x.get("effet_rebond_pct", 0.0)))) / 100.0) for x in liste_dec), 1)
    opex_hors_en = round(sum(float(x.get("opex_annuel_var_ke", 0.0)) for x in liste_dec), 1)
    eco_energie_ke = round((gain_mwh * prix_mwh) / 1000.0, 1)
    opex_total_var = round(opex_hors_en - eco_energie_ke, 1)  # négatif = économie nette

    part_emp = min(100.0, max(0.0, float(dossier.get("part_emprunt_pct", 70.0))))
    duree_emp = max(1, int(dossier.get("duree_emprunt_ans", 7)))
    taux_emp = max(0.0, float(dossier.get("taux_emprunt_pct", 3.5)))
    emprunt_ke = round(capex_net * (part_emp / 100.0), 1)
    apport_ke = round(capex_net - emprunt_ke, 1)
    annuite_ke = calculer_annuite_emprunt(emprunt_ke, taux_emp, duree_emp)

    obj_pct = float(dossier.get("objectif_reduction_ges_pct", 30.0))
    ges_cible_t = round(max(0.0, ges_t0 * (1.0 - obj_pct / 100.0)), 1)
    ges_apres_dec_t = round(max(0.0, ges_t0 - ges_evites), 1)
    red_reelle_pct = round((ges_evites / ges_t0) * 100.0, 1) if ges_t0 > 0 else 0.0

    prix_comp = max(0.0, float(dossier.get("cout_compensation_eur_t", 45.0)))
    tonnes_neutralite = ges_apres_dec_t
    cout_neutralite_ke = round((tonnes_neutralite * prix_comp) / 1000.0, 1)

    comp_active = bool(dossier.get("compensation_active", False))
    part_comp_pct = float(dossier.get("part_compensee_objectif_pct", 0.0)) if comp_active else 0.0
    tonnes_comp = round(ges_apres_dec_t * (part_comp_pct / 100.0), 1) if comp_active else 0.0
    cout_comp_ke = round((tonnes_comp * prix_comp) / 1000.0, 1)
    ges_residuel_t = round(max(0.0, ges_apres_dec_t - tonnes_comp), 1)

    # Contrôle réglementaire
    red_flags: List[str] = []
    vigilances: List[str] = []
    controles_reg: List[Dict[str, str]] = []
    manq_map = dossier.get("reg_manquements", {})
    nb_non, nb_part = 0, 0

    for k_reg, meta in NORMES.items():
        etat = str(dossier.get(k_reg, "Partiel"))
        manqs = manq_map.get(k_reg, []) if isinstance(manq_map, dict) else []
        manqs_str = " ; ".join(manqs) if manqs else ("-" if etat in ("Oui", "Non applicable") else "À préciser")
        if etat == "Non":
            nb_non += 1
            statut_r = "Non conforme"
            red_flags.append(f"Non-conformité réglementaire : {meta['label']} ({manqs_str}).")
        elif etat == "Partiel":
            nb_part += 1
            statut_r = "Partiel / En cours"
            vigilances.append(f"Conformité partielle : {meta['label']} — {manqs_str}.")
        elif etat == "Oui":
            statut_r = "Conforme"
        else:
            statut_r = "Non applicable"

        controles_reg.append({
            "Exigence réglementaire": meta["label"],
            "État": etat,
            "Statut": statut_r,
            "Manquements identifiés": manqs_str,
            "Risque juridique / sanction": meta["juridique"] if etat in ("Partiel", "Non") else "Maîtrisé / Sans objet",
            "Risque économique": meta["economique"] if etat in ("Partiel", "Non") else "Sans objet",
        })

    dette_th = float(dossier.get("dette_thermique_ke", 0.0))
    part_verte = float(dossier.get("part_verte_depenses_pct", 0.0))
    if dette_th > 800.0 and part_verte < 40.0:
        red_flags.append("Dette thermique importante sans part verte suffisante dans les investissements (< 40 %).")
    if red_reelle_pct + 2.0 < obj_pct:
        vigilances.append(f"Réduction réelle projetée ({red_reelle_pct:.1f} %) en retrait de l'objectif ({obj_pct:.0f} %).")
    if comp_active:
        if not bool(dossier.get("qualite_compensation_ok", True)):
            red_flags.append("Compensation envisagée sans critères de qualité / additionnalité / traçabilité validés.")
        if part_comp_pct > 25.0 and red_reelle_pct < 15.0:
            red_flags.append(f"Recours excessif à la compensation ({part_comp_pct:.0f} %) avec faible réduction à la source ({red_reelle_pct:.1f} %).")
        elif part_comp_pct > 15.0:
            vigilances.append(f"Part de compensation significative ({part_comp_pct:.0f} %) : budget annuel de {cout_comp_ke:.1f} k€/an.")

    preuves_ok = bool(dossier.get("preuves_validees", False))

    # 5 axes (T0 vs Projeté)
    axe_carbone_t0 = max(25.0, min(85.0, 52.0 - var_retro_pct * 0.6))
    axe_carbone_proj = max(25.0, min(95.0, axe_carbone_t0 + red_reelle_pct * 0.9 - (10.0 if comp_active and part_comp_pct > 25.0 and red_reelle_pct < 15.0 else 0.0)))

    axe_energie_t0 = max(25.0, min(85.0, 58.0 + part_verte * 0.25 - (12.0 if dette_th > 1500.0 else (6.0 if dette_th > 600.0 else 0.0))))
    gain_e_pct = (gain_mwh / energie_t0 * 100.0) if energie_t0 > 0 else 0.0
    axe_energie_proj = max(25.0, min(95.0, axe_energie_t0 + gain_e_pct * 0.85))

    axe_ress_t0 = max(25.0, min(90.0, 0.5 * float(dossier.get("taux_valorisation_dechets_pct", 50.0)) + 0.35 * float(dossier.get("sobriete_fonciere_pct", 60.0)) + 10.0))
    bonus_ress = 8.0 if any(k in str(x.get("type_decision", "")).lower() for x in liste_dec for k in ("circulaire", "réemploi", "foncier", "achats")) else 0.0
    axe_ress_proj = min(95.0, axe_ress_t0 + bonus_ress)

    axe_normes_t0 = max(20.0, 90.0 - nb_non * 20.0 - nb_part * 8.0)
    axe_normes_proj = min(95.0, axe_normes_t0 + (6.0 if len(liste_dec) > 0 and nb_non == 0 else 0.0))

    axe_preuves_t0 = 82.0 if preuves_ok else 45.0
    axe_preuves_proj = 85.0 if preuves_ok else 52.0

    score_brut = round(min(94.0, max(35.0, (axe_carbone_proj + axe_energie_proj + axe_ress_proj + axe_normes_proj) / 4.0 + 4.0)), 1)
    ret_rf = round(len(red_flags) * 9.0, 1)
    ret_vig = round(min(12.0, len(vigilances) * 2.0), 1)
    ret_prv = 0.0 if preuves_ok else 8.0
    total_ret = round(ret_rf + ret_vig + ret_prv, 1)
    score_pondere = round(max(0.0, min(100.0, score_brut - total_ret)), 1)
    ecart_seuil = round(score_pondere - SEUIL_POSITIF, 1)

    explication_note = (
        f"Base environnementale projetée {score_brut:.1f}/100 (moyenne des 4 axes opérationnels + 4 pt) "
        f"- retenues ciblées {total_ret:.1f} pt (Red Flags : -{ret_rf:.1f}, vigilances : -{ret_vig:.1f}, "
        f"preuves : -{ret_prv:.1f}) = {score_pondere:.1f}/100."
    )

    conditions_liste = [
        {
            "libelle": f"Note globale pondérée >= {SEUIL_POSITIF:.0f}/100",
            "validee": score_pondere >= SEUIL_POSITIF,
            "detail": f"{score_pondere:.1f}/100 ({ecart_seuil:+.1f} pt vs seuil)",
        },
        {
            "libelle": "Absence de Red Flag environnemental ou réglementaire bloquant",
            "validee": len(red_flags) == 0,
            "detail": "Aucun Red Flag bloquant" if len(red_flags) == 0 else f"{len(red_flags)} Red Flag(s) détecté(s)",
        },
        {
            "libelle": "Cohérence de la trajectoire, des décisions et de la compensation",
            "validee": (not comp_active or part_comp_pct <= 25.0 or red_reelle_pct >= 15.0),
            "detail": f"{len(liste_dec)} décision(s) | GES évités nets : {ges_evites:.1f} t/an ({red_reelle_pct:.1f} %)",
        },
        {
            "libelle": "Pièces justificatives environnementales & bilans validés",
            "validee": preuves_ok,
            "detail": "Socle probant validé" if preuves_ok else "Données indicatives / à consolider",
        },
    ]

    if all(c["validee"] for c in conditions_liste) and len(vigilances) <= 1:
        statut = "Positif"
    elif score_pondere >= SEUIL_POSITIF and len(red_flags) == 0 and preuves_ok:
        statut = "Positif sous condition"
    elif score_pondere >= 45.0:
        statut = "Vigilance / À renforcer"
    else:
        statut = "Défavorable / À revoir"

    # Trajectoire annuelle
    rows_traj = []
    ges_n2 = round((ges_n3 + ges_n1) / 2.0, 1)
    for per, val in [("N-3", ges_n3), ("N-2", ges_n2), ("N-1", ges_n1), ("T0", ges_t0)]:
        rows_traj.append({
            "Période": per,
            "Tendanciel (tCO2e)": round(val, 1),
            "Avec décisions (tCO2e)": round(val, 1),
            "Résiduel final (tCO2e)": round(val, 1),
            "Objectif cible (tCO2e)": round(ges_t0, 1),
            "Apport + Emprunt (k€)": 0.0,
            "Économies / Coûts (k€)": 0.0,
            "Trésorerie cumulée (k€)": 0.0,
        })

    solde_cum = 0.0
    ramp = min(2, horizon)
    for y in range(1, horizon + 1):
        frac = min(1.0, y / float(ramp)) if len(liste_dec) > 0 else 0.0
        g_dec = round(max(0.0, ges_t0 - ges_evites * frac), 1)
        c_y = round(g_dec * (part_comp_pct / 100.0), 1) if comp_active else 0.0
        g_res = round(max(0.0, g_dec - c_y), 1)
        g_obj = round(ges_t0 - (ges_t0 - ges_cible_t) * (y / float(horizon)), 1)

        sortie_inv = round((apport_ke if y == 1 else 0.0) + (annuite_ke if y <= duree_emp else 0.0), 1)
        cout_c_y = round((c_y * prix_comp) / 1000.0, 1) if comp_active else 0.0
        flux_exp = round(-opex_total_var * frac - cout_c_y, 1)
        solde_cum = round(solde_cum - sortie_inv + flux_exp, 1)

        rows_traj.append({
            "Période": f"T+{y}",
            "Tendanciel (tCO2e)": round(ges_t0, 1),
            "Avec décisions (tCO2e)": g_dec,
            "Résiduel final (tCO2e)": g_res,
            "Objectif cible (tCO2e)": g_obj,
            "Apport + Emprunt (k€)": sortie_inv,
            "Économies / Coûts (k€)": flux_exp,
            "Trésorerie cumulée (k€)": solde_cum,
        })

    df_traj = pd.DataFrame(rows_traj)

    # Textes par défaut
    profil = dossier["profil_entite"]
    p_info = PROFILS_ENTITE[profil]
    comp_txt = (
        f"Compensation active ({part_comp_pct:.0f} % -> {tonnes_comp:.1f} t/an, coût {cout_comp_ke:.1f} k€/an, résiduel final {ges_residuel_t:.1f} t/an)."
        if comp_active
        else f"Aucune compensation activée (pour viser la neutralité carbone : {tonnes_neutralite:.1f} t/an à compenser, soit ~{cout_neutralite_ke:.1f} k€/an)."
    )

    diag_defaut = (
        f"- Profil : {profil} (NAF {dossier.get('code_naf', '')} • CP {dossier.get('code_postal', '')}).\n"
        f"- Historique & T0 : évolution rétrospective GES de {var_retro_pct:+.1f} %, émissions brutes T0 de {ges_t0:.0f} tCO2e/an, énergie T0 de {energie_t0:.0f} MWh/an (facture ~{facture_t0_ke:.0f} k€/an), dette thermique {dette_th:.0f} k€.\n"
        f"- Projection ({horizon} ans, {len(liste_dec)} décision(s)) : CAPEX net {capex_net:.0f} k€ (apport {apport_ke:.0f} k€, emprunt {emprunt_ke:.0f} k€ soit {annuite_ke:.1f} k€/an sur {duree_emp} ans), GES évités nets {ges_evites:.1f} tCO2e/an (-{red_reelle_pct:.1f} % vs cible -{obj_pct:.0f} %), variation nette OPEX {opex_total_var:+.1f} k€/an, trésorerie cumulée à T+{horizon} : {solde_cum:+.1f} k€.\n"
        f"- Neutralité & Compensation : {comp_txt}"
    )

    recos_defaut = (
        f"- [Réduction avant compensation] Prioriser la sobriété et l'efficacité énergétique/opérationnelle avant toute compensation.\n"
        f"- [Leviers financiers mobilisables] {p_info['leviers_fin']}.\n"
        f"- [Conformité & preuves] Sécuriser les justificatifs et lever les manquements sur : {p_info['cadre_type']}."
    )

    diag_ret = str(dossier.get("diagnostic_editable") or "").strip() or diag_defaut
    recos_ret = str(dossier.get("recommandations_editables") or "").strip() or recos_defaut
    rf_txt = " ; ".join(red_flags) if red_flags else "Aucun Red Flag automatique."
    vig_txt = " ; ".join(vigilances) if vigilances else "Points de vigilance contenus."

    avis_defaut = (
        f"{NOM_SOLUTION} — AVIS EXPERT ENVIRONNEMENTAL (EN AMONT DU COMITÉ)\n"
        f"Dossier : {dossier['nom_cible']} — Profil : {profil} (NAF {dossier['code_naf']})\n"
        f"Orientation d'avis expert : « {statut} » — Note pondérée : {score_pondere:.1f}/100 ({ecart_seuil:+.1f} pt vs seuil 65/100).\n"
        f"Méthode de notation : {explication_note}\n\n"
        f"1. Diagnostic environnemental, décisions et trajectoire :\n{diag_ret}\n\n"
        f"2. Red Flags relevés : {rf_txt}\n"
        f"3. Points de vigilance : {vig_txt}\n\n"
        f"4. Recommandations et leviers :\n{recos_ret}\n\n"
        f"{MENTION_IDENTITE}"
    )
    avis_ret = str(dossier.get("avis_editable") or "").strip() or avis_defaut

    axes_5 = [
        {"Axe": "1. Carbone & Trajectoire", "Situation actuelle T0 (/100)": round(axe_carbone_t0, 1), "Situation projetée (/100)": round(axe_carbone_proj, 1)},
        {"Axe": "2. Énergie & Bâti", "Situation actuelle T0 (/100)": round(axe_energie_t0, 1), "Situation projetée (/100)": round(axe_energie_proj, 1)},
        {"Axe": "3. Ressources & Déchets", "Situation actuelle T0 (/100)": round(axe_ress_t0, 1), "Situation projetée (/100)": round(axe_ress_proj, 1)},
        {"Axe": "4. Conformité normes", "Situation actuelle T0 (/100)": round(axe_normes_t0, 1), "Situation projetée (/100)": round(axe_normes_proj, 1)},
        {"Axe": "5. Preuves & Fiabilité", "Situation actuelle T0 (/100)": round(axe_preuves_t0, 1), "Situation projetée (/100)": round(axe_preuves_proj, 1)},
    ]

    return {
        "ges_t0": ges_t0,
        "ges_evites": ges_evites,
        "red_reelle_pct": red_reelle_pct,
        "tonnes_neutralite": tonnes_neutralite,
        "cout_neutralite_ke": cout_neutralite_ke,
        "capex_net": capex_net,
        "emprunt_ke": emprunt_ke,
        "apport_ke": apport_ke,
        "annuite_ke": annuite_ke,
        "duree_emp": duree_emp,
        "opex_total_var": opex_total_var,
        "solde_fin": solde_cum,
        "comp_active": comp_active,
        "score_brut": score_brut,
        "ret_rf": ret_rf,
        "ret_vig": ret_vig,
        "ret_prv": ret_prv,
        "score_pondere": score_pondere,
        "ecart_seuil": ecart_seuil,
        "statut": statut,
        "explication_note": explication_note,
        "axes_5": axes_5,
        "conditions_liste": conditions_liste,
        "controles_reg": controles_reg,
        "red_flags": red_flags,
        "vigilances": vigilances,
        "df_traj": df_traj,
        "diag_defaut": diag_defaut,
        "recos_defaut": recos_defaut,
        "avis_defaut": avis_defaut,
        "diag_retenu": diag_ret,
        "recos_retenues": recos_ret,
        "avis_retenu": avis_ret,
    }


def build_excel_export(dossier: Dict[str, Any], b: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    df_synth = pd.DataFrame([{
        "Dossier": dossier["nom_cible"],
        "Profil": dossier["profil_entite"],
        "Code NAF": dossier["code_naf"],
        "Code Postal": dossier["code_postal"],
        "Note pondérée (/100)": b["score_pondere"],
        "Avis expert": b["statut"],
        "GES T0 (t/an)": b["ges_t0"],
        "GES évités nets (t/an)": b["ges_evites"],
        "Reste neutralité (t/an)": b["tonnes_neutralite"],
        "CAPEX net (k€)": b["capex_net"],
        "Annuité emprunt (k€/an)": b["annuite_ke"],
        "Trésorerie cumulée fin horizon (k€)": b["solde_fin"],
    }])
    df_dec = pd.DataFrame(dossier["decisions_liste"]) if dossier["decisions_liste"] else pd.DataFrame([{"Décision": "Aucune décision"}])
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_synth.to_excel(writer, sheet_name="Synthese", index=False)
        b["df_traj"].to_excel(writer, sheet_name="Trajectoire_Annuelle", index=False)
        df_dec.to_excel(writer, sheet_name="Decisions", index=False)
        pd.DataFrame(b["controles_reg"]).to_excel(writer, sheet_name="Risques_Reglementaires", index=False)
        pd.DataFrame(b["axes_5"]).to_excel(writer, sheet_name="5_Axes_Scores", index=False)
    buf.seek(0)
    return buf.getvalue()


def build_tbi_ru_html(dossier: Dict[str, Any], b: Dict[str, Any]) -> str:
    """Génère le rapport HTML autonome prêt à imprimer en A4 PDF (utilisé uniquement pour le bouton Télécharger)."""
    nom = html.escape(dossier["nom_cible"])
    profil = html.escape(dossier["profil_entite"])

    # Radar vectoriel léger inclus uniquement dans le fichier HTML téléchargeable
    cx, cy, r_max, n = 210, 155, 85, 5
    pts_t0, pts_pr, grid_svg = [], [], []
    for rf in (0.25, 0.5, 0.75, 1.0):
        ring = " ".join(
            f"{cx + r_max * rf * math.cos(-math.pi/2 + 2*math.pi*i/n):.1f},{cy + r_max * rf * math.sin(-math.pi/2 + 2*math.pi*i/n):.1f}"
            for i in range(n)
        )
        grid_svg.append(f'<polygon points="{ring}" fill="none" stroke="#cbd5e1" stroke-width="0.8"/>')
    for i, ax in enumerate(b["axes_5"]):
        ang = -math.pi / 2 + 2 * math.pi * i / n
        v0, vp = ax["Situation actuelle T0 (/100)"], ax["Situation projetée (/100)"]
        pts_t0.append(f"{cx + (v0/100.0)*r_max*math.cos(ang):.1f},{cy + (v0/100.0)*r_max*math.sin(ang):.1f}")
        pts_pr.append(f"{cx + (vp/100.0)*r_max*math.cos(ang):.1f},{cy + (vp/100.0)*r_max*math.sin(ang):.1f}")
        lx, ly = cx + (r_max + 20) * math.cos(ang), cy + (r_max + 20) * math.sin(ang)
        grid_svg.append(f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="9.5" text-anchor="middle" fill="#0f172a">{html.escape(ax["Axe"])} ({v0:.0f}->{vp:.0f})</text>')
    radar_svg = (
        f'<svg viewBox="0 0 420 305" width="100%" height="260" xmlns="http://www.w3.org/2000/svg">'
        f'{"".join(grid_svg)}'
        f'<polygon points="{" ".join(pts_t0)}" fill="rgba(100,116,139,0.15)" stroke="#64748b" stroke-width="1.5" stroke-dasharray="4,3"/>'
        f'<polygon points="{" ".join(pts_pr)}" fill="rgba(29,78,216,0.22)" stroke="#1d4ed8" stroke-width="2.2"/>'
        f'</svg>'
    )

    conds_html = "".join(
        f"<li><strong>{'[OK]' if c['validee'] else '[NON]'} {html.escape(c['libelle'])}</strong> — {html.escape(c['detail'])}</li>"
        for c in b["conditions_liste"]
    )
    rows_reg = "".join(
        f"<tr><td><strong>{html.escape(r['Exigence réglementaire'])}</strong></td>"
        f"<td>{html.escape(r['Statut'])}</td>"
        f"<td>{html.escape(r['Manquements identifiés'])}</td>"
        f"<td>{html.escape(r['Risque juridique / sanction'])}</td></tr>"
        for r in b["controles_reg"]
    )
    avis_html = "<br><br>".join(html.escape(p).replace("\n", "<br>") for p in b["avis_retenu"].split("\n\n"))

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>TBI-RU — {nom}</title>
<style>
  @page {{ size: A4; margin: 12mm; }}
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; margin: 0; padding: 18px; font-size: 11px; line-height: 1.4; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: center; background: #1e3a8a; color: #fff; padding: 14px 18px; border-radius: 8px; margin-bottom: 12px; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px; }}
  .box {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 12px; background: #f8fafc; margin-bottom: 10px; }}
  h2 {{ margin: 0 0 6px 0; font-size: 12px; color: #1e3a8a; text-transform: uppercase; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 10px; background: #fff; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px; text-align: left; vertical-align: top; }}
  th {{ background: #e2e8f0; }}
</style></head><body>
  <div class="hdr">
    <div>
      <div style="font-size:10px;color:#bfdbfe;text-transform:uppercase;">{html.escape(NOM_SOLUTION)} • RAPPORT TBI-RU</div>
      <div style="font-size:18px;font-weight:800;margin:3px 0;">{nom} ({profil})</div>
      <div style="color:#dbeafe;">NAF : {html.escape(dossier['code_naf'])} • CP : {html.escape(dossier['code_postal'])} • GES évités : {b['ges_evites']:.1f} t/an • CAPEX net : {b['capex_net']:.0f} k€</div>
    </div>
    <div style="text-align:right;">
      <div style="font-size:22px;font-weight:800;">{b['score_pondere']:.1f} / 100</div>
      <div>Écart seuil 65 : {b['ecart_seuil']:+.1f} pt</div>
      <div style="font-weight:700;">Avis : {html.escape(b['statut'])}</div>
    </div>
  </div>
  <div class="box"><strong>Décomposition de la note :</strong> {html.escape(b['explication_note'])}</div>
  <div class="grid">
    <div class="box"><h2>5 Axes (T0 vs Projeté)</h2>{radar_svg}</div>
    <div class="box"><h2>4 Conditions cumulatives</h2><ul>{conds_html}</ul></div>
  </div>
  <div class="box" style="background:#fff;">
    <h2>Contrôle réglementaire &amp; risques</h2>
    <table><thead><tr><th>Exigence</th><th>Statut</th><th>Manquements</th><th>Risque juridique</th></tr></thead><tbody>{rows_reg}</tbody></table>
  </div>
  <div class="box" style="background:#fff;"><h2>Avis expert rédigé</h2><div>{avis_html}</div></div>
  <div style="font-size:9.5px;color:#64748b;margin-top:10px;">{html.escape(MENTION_IDENTITE)} — Généré le {date.today().isoformat()}</div>
</body></html>"""


# =============================================================================
# INITIALISATION DE LA SESSION & BARRE LATÉRALE
# =============================================================================
if "dossiers_vert" not in st.session_state:
    sb_init = init_supabase_client()
    loaded = load_vert_from_supabase(sb_init)
    st.session_state.dossiers_vert = loaded if loaded else default_dossiers_vert()

if "active_vert_id" not in st.session_state:
    st.session_state.active_vert_id = st.session_state.dossiers_vert[0]["id"]

sb_client = init_supabase_client()
st.sidebar.title(NOM_SOLUTION)
st.sidebar.caption(SIGNATURE_SOLUTION)
if sb_client is not None:
    st.sidebar.success("Connecté à Supabase Cloud")
else:
    st.sidebar.info("Mode Démo Local actif")

dossiers_all = st.session_state.dossiers_vert
labels_map = {x["id"]: x["nom_cible"] for x in dossiers_all}
cur_idx = next((i for i, x in enumerate(dossiers_all) if x["id"] == st.session_state.active_vert_id), 0)
sel_id = st.sidebar.selectbox("Dossier actif", options=[x["id"] for x in dossiers_all], format_func=lambda x: labels_map.get(x, x), index=cur_idx)
st.session_state.active_vert_id = sel_id

vue_active = st.sidebar.radio("Navigation", options=["Audit & Simulation", "Portefeuille multi-profils"])

with st.sidebar.expander("Nouveau dossier Vert"):
    with st.form("form_new_dossier"):
        new_nom = st.text_input("Nom de la cible", placeholder="Ex. Commune de Val-d'Ille")
        new_prof = st.selectbox("Profil d'entité", options=list(PROFILS_ENTITE.keys()))
        new_cp = st.text_input("Code postal", value="35000")
        new_naf = st.text_input("Code NAF", value=PROFILS_ENTITE[new_prof]["code_naf_type"])
        if st.form_submit_button("Créer le dossier") and new_nom.strip():
            nid = f"vert-{len(dossiers_all)+1}-{int(datetime.utcnow().timestamp())}"
            st.session_state.dossiers_vert.append(sanitize_dossier({
                "id": nid,
                "nom_cible": new_nom.strip(),
                "profil_entite": new_prof,
                "code_postal": new_cp.strip() or "35000",
                "code_naf": new_naf.strip() or PROFILS_ENTITE[new_prof]["code_naf_type"],
            }, len(dossiers_all) + 1))
            st.session_state.active_vert_id = nid
            st.rerun()

st.sidebar.markdown("---")
st.sidebar.caption(MENTION_IDENTITE)


# =============================================================================
# VUE PORTEFEUILLE MULTI-PROFILS
# =============================================================================
if vue_active == "Portefeuille multi-profils":
    st.title(f"{NOM_SOLUTION} — Portefeuille multi-profils")
    st.caption(SIGNATURE_SOLUTION)
    rows_pf = []
    for i, item in enumerate(st.session_state.dossiers_vert):
        ds = sanitize_dossier(item, i + 1)
        ev = evaluer_dossier(ds)
        rows_pf.append({
            "Dossier": ds["nom_cible"],
            "Profil": ds["profil_entite"],
            "NAF": ds["code_naf"],
            "CP": ds["code_postal"],
            "Décisions": len(ds["decisions_liste"]),
            "GES T0 (t/an)": ev["ges_t0"],
            "GES évités (t/an)": ev["ges_evites"],
            "Reste neutralité (t/an)": ev["tonnes_neutralite"],
            "CAPEX net (k€)": ev["capex_net"],
            "Red Flags": len(ev["red_flags"]),
            "Note pondérée (/100)": ev["score_pondere"],
            "Avis expert": ev["statut"],
        })
    st.dataframe(pd.DataFrame(rows_pf), use_container_width=True)

# =============================================================================
# VUE AUDIT & SIMULATION (4 ONGLETS COMPLETS)
# =============================================================================
else:
    idx_d = next((i for i, x in enumerate(st.session_state.dossiers_vert) if x["id"] == st.session_state.active_vert_id), 0)
    d = sanitize_dossier(st.session_state.dossiers_vert[idx_d], idx_d + 1)
    st.session_state.dossiers_vert[idx_d] = d
    bilan_top = evaluer_dossier(d)

    # En-tête natif permanent (remplace le bandeau HTML complexe sans risque de crash)
    top_l, top_r1, top_r2 = st.columns([2.2, 0.9, 0.9])
    with top_l:
        st.title(f"{d['nom_cible']}")
        st.caption(f"**{d['profil_entite']}** • NAF : **{d['code_naf']}** • CP : **{d['code_postal']}** • Seuil positif : **65/100**")
    with top_r1:
        st.metric("Note globale pondérée", f"{bilan_top['score_pondere']:.1f} / 100", f"{bilan_top['ecart_seuil']:+.1f} pt vs 65")
    with top_r2:
        st.metric("Avis expert (amont comité)", bilan_top["statut"])

    st.markdown("---")

    t1, t2, t3, t4 = st.tabs([
        "1. Données, Comptes & 3 Horizons",
        "2. Décisions Paramétriques & Neutralité",
        "3. Normes & Risques Réglementaires",
        "4. Trajectoires, 5 Axes, Note & Avis",
    ])

    # -------------------------------------------------------------------------
    # ONGLET 1 : IDENTITÉ, 3 MÉTHODES D'ENTRÉE & 3 HORIZONS
    # -------------------------------------------------------------------------
    with t1:
        id1, id2, id3, id4 = st.columns([1.4, 0.7, 0.7, 0.9])
        profils_keys = list(PROFILS_ENTITE.keys())
        d["profil_entite"] = id1.selectbox("Profil d'entité", profils_keys, index=profils_keys.index(d["profil_entite"]))
        d["code_naf"] = id2.text_input("Code NAF", value=str(d["code_naf"]))
        d["code_postal"] = id3.text_input("Code postal", value=str(d["code_postal"]))
        d["preuves_validees"] = id4.checkbox("Preuves / bilans validés", value=bool(d["preuves_validees"]))

        methodes = [
            "1. Bilan GES existant (diagnostiqueur)",
            "2. Import des comptes (CSV / Excel / FEC)",
            "3. Estimation à partir des factures / données d'activité",
        ]
        cur_m = d.get("methode_saisie", methodes[2])
        d["methode_saisie"] = st.radio("Méthode d'alimentation du dossier :", methodes, index=methodes.index(cur_m) if cur_m in methodes else 2, horizontal=True)

        if d["methode_saisie"] == methodes[1]:
            st.markdown("#### Import de votre balance comptable ou FEC (.csv / .xlsx)")
            up_file = st.file_uploader("Télécharger un fichier comptable", type=["csv", "xlsx", "xls"], key=f"up_{d['id']}")
            d["taux_evol_activite_pct"] = st.slider("Évolution annuelle de l'activité sur 3 ans (%) — pour reconstituer le rétrospectif", -15.0, 20.0, float(d["taux_evol_activite_pct"]), 1.0, key=f"evc_{d['id']}")
            if up_file is not None:
                df_res, total_ges_fec, err_msg = analyser_fichier_comptable(up_file)
                if err_msg:
                    st.error(err_msg)
                elif df_res is not None:
                    st.dataframe(df_res, use_container_width=True)
                    st.success(f"Estimation comptable calculée : {total_ges_fec:.1f} tCO2e / an.")
                    if st.button("Appliquer aux 3 horizons (comptabilité)", key=f"btn_fec_{d['id']}"):
                        d["ges_brut_t0_t"] = total_ges_fec
                        ev = d["taux_evol_activite_pct"]
                        f_n1 = 1.0 / (1.0 + ev / 100.0) if (1.0 + ev / 100.0) > 0.2 else 1.0
                        d["ges_retro_n1_t"] = round(total_ges_fec * f_n1, 1)
                        d["ges_retro_n3_t"] = round(total_ges_fec * (f_n1 ** 3), 1)
                        d["preuves_validees"] = False
                        st.rerun()

        elif d["methode_saisie"] == methodes[2]:
            st.markdown("#### Estimation rapide à partir des factures & données d'activité")
            e1, e2, e3, e4 = st.columns(4)
            with e1:
                d["est_elec_mwh"] = st.number_input("Électricité (MWh/an)", min_value=0.0, value=float(d["est_elec_mwh"]), step=25.0, key=f"el_{d['id']}")
                d["fe_elec_kg_mwh"] = st.number_input("Facteur élec (kgCO2e/MWh)", min_value=0.0, value=float(d["fe_elec_kg_mwh"]), step=5.0, key=f"fel_{d['id']}")
            with e2:
                d["est_gaz_mwh"] = st.number_input("Gaz / fioul / chaleur (MWh/an)", min_value=0.0, value=float(d["est_gaz_mwh"]), step=25.0, key=f"gz_{d['id']}")
                d["fe_gaz_kg_mwh"] = st.number_input("Facteur gaz (kgCO2e/MWh)", min_value=0.0, value=float(d["fe_gaz_kg_mwh"]), step=5.0, key=f"fgz_{d['id']}")
            with e3:
                d["est_carburant_l"] = st.number_input("Carburants (litres/an)", min_value=0.0, value=float(d["est_carburant_l"]), step=500.0, key=f"cb_{d['id']}")
                d["fe_carburant_kg_l"] = st.number_input("Facteur carburant (kgCO2e/L)", min_value=0.0, value=float(d["fe_carburant_kg_l"]), step=0.1, key=f"fcb_{d['id']}")
            with e4:
                d["est_achats_ke"] = st.number_input("Achats & prestations (k€/an)", min_value=0.0, value=float(d["est_achats_ke"]), step=50.0, key=f"ac_{d['id']}")
                d["fe_achats_kg_ke"] = st.number_input("Facteur achats (kgCO2e/k€)", min_value=0.0, value=float(d["fe_achats_kg_ke"]), step=20.0, key=f"fac_{d['id']}")

            d["taux_evol_activite_pct"] = st.slider("Évolution annuelle moyenne sur 3 ans (%) — pour reconstituer N-3 et N-1", -15.0, 20.0, float(d["taux_evol_activite_pct"]), 1.0, key=f"evf_{d['id']}")
            ges_est = estimer_ges_activite(d)
            en_est = round(float(d["est_elec_mwh"]) + float(d["est_gaz_mwh"]), 1)
            st.write(f"**Estimation calculée :** **{ges_est:.1f} tCO2e/an** (et **{en_est:.0f} MWh/an** d'énergie).")
            if st.button("Appliquer aux 3 horizons (factures)", key=f"btn_fac_{d['id']}"):
                d["ges_brut_t0_t"] = ges_est
                if en_est > 0:
                    d["energie_t0_mwh"] = en_est
                ev = d["taux_evol_activite_pct"]
                f_n1 = 1.0 / (1.0 + ev / 100.0) if (1.0 + ev / 100.0) > 0.2 else 1.0
                d["ges_retro_n1_t"] = round(ges_est * f_n1, 1)
                d["ges_retro_n3_t"] = round(ges_est * (f_n1 ** 3), 1)
                st.rerun()

        st.markdown("---")
        st.markdown("#### Les 3 horizons consolidés (Rétrospectif • État des lieux T0 • Projection)")
        h1, h2, h3 = st.columns(3)
        with h1:
            st.markdown("**1. Rétrospectif (N-3 -> N-1)**")
            d["ges_retro_n3_t"] = st.number_input("GES historiques N-3 (tCO2e/an)", min_value=0.0, value=float(d["ges_retro_n3_t"]), step=20.0, key=f"n3_{d['id']}")
            d["ges_retro_n1_t"] = st.number_input("GES historiques N-1 (tCO2e/an)", min_value=0.0, value=float(d["ges_retro_n1_t"]), step=20.0, key=f"n1_{d['id']}")
        with h2:
            st.markdown("**2. État des lieux à date (T0)**")
            d["ges_brut_t0_t"] = st.number_input("GES bruts T0 (tCO2e/an)", min_value=0.0, value=float(d["ges_brut_t0_t"]), step=20.0, key=f"t0_{d['id']}")
            d["energie_t0_mwh"] = st.number_input("Consommation énergie T0 (MWh/an)", min_value=0.0, value=float(d["energie_t0_mwh"]), step=50.0, key=f"et0_{d['id']}")
            d["prix_energie_eur_mwh"] = st.number_input("Prix moyen énergie (€/MWh)", min_value=0.0, value=float(d["prix_energie_eur_mwh"]), step=5.0, key=f"pm_{d['id']}")
            d["dette_thermique_ke"] = st.number_input("Dette thermique bâti (k€)", min_value=0.0, value=float(d["dette_thermique_ke"]), step=50.0, key=f"dt_{d['id']}")
        with h3:
            st.markdown("**3. Projection & Indicateurs terrain**")
            d["horizon_ans"] = st.number_input("Horizon de projection (années)", 1, 20, int(d["horizon_ans"]), 1, key=f"hor_{d['id']}")
            d["part_verte_depenses_pct"] = st.slider("Part verte des dépenses (%)", 0.0, 100.0, float(d["part_verte_depenses_pct"]), 1.0, key=f"pv_{d['id']}")
            d["taux_valorisation_dechets_pct"] = st.slider("Valorisation déchets (%)", 0.0, 100.0, float(d["taux_valorisation_dechets_pct"]), 1.0, key=f"vd_{d['id']}")
            d["sobriete_fonciere_pct"] = st.slider("Sobriété foncière (%)", 0.0, 100.0, float(d["sobriete_fonciere_pct"]), 1.0, key=f"sf_{d['id']}")

        with st.expander("Où trouver les données (Dépenses vertes, Déchets, Sobriété foncière) ?"):
            st.markdown(
                "- **Part des dépenses vertes :** Comptabilité analytique ou grand livre (`21x`, `60x`, `61x` dédiés rénovation/sobriété) ou annexe **Budget Vert (I4CE)** pour les collectivités.\n"
                "- **Valorisation des déchets :** Bilans annuels des prestataires de collecte, **registre chronologique des déchets**, **Trackdéchets** ou **RPQS**.\n"
                "- **Sobriété foncière :** Ratio surfaces réhabilitées vs artificialisées neuves, ou **Portail national de l'artificialisation des sols** (Cerema)."
            )

    # -------------------------------------------------------------------------
    # ONGLET 2 : DÉCISIONS PARAMÉTRIQUES PAR PROFIL & NEUTRALITÉ CARBONE
    # -------------------------------------------------------------------------
    with t2:
        ev_live = evaluer_dossier(d)
        st.subheader("Bilan en temps réel vers la neutralité carbone")
        n1, n2, n3, n4 = st.columns(4)
        n1.metric("Émissions initiales (T0)", f"{ev_live['ges_t0']:.0f} t/an")
        n2.metric("GES évités nets", f"-{ev_live['ges_evites']:.1f} t/an", f"-{ev_live['red_reelle_pct']:.1f} %")
        n3.metric("Reste à compenser (neutralité)", f"{ev_live['tonnes_neutralite']:.1f} t/an")
        n4.metric("Coût annuel pour neutralité", f"{ev_live['cout_neutralite_ke']:.1f} k€/an", f"à {float(d['cout_compensation_eur_t']):.0f} €/t")

        st.markdown("---")
        st.subheader(f"Calculateur paramétrique de décision ({d['profil_entite']})")
        familles = DECISIONS_PAR_PROFIL.get(d["profil_entite"], DECISIONS_PAR_PROFIL["Entreprise (PME / ETI)"])
        sel_fam = st.selectbox("Choisir une famille de décision :", options=familles, key=f"fam_{d['id']}")

        p_nom, p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond, p_note = "", 0.0, 0.0, 0.0, 0.0, 0.0, 10.0, ""

        if "paramétrique m²" in sel_fam:
            pc1, pc2 = st.columns(2)
            surf = pc1.number_input("Surface concernée (m²)", min_value=10.0, value=1000.0, step=100.0, key=f"ps_{d['id']}")
            chauf = pc2.selectbox("Chauffage actuel", ["Gaz naturel", "Fioul", "Électricité"], key=f"pch_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({surf:.0f} m², {chauf})"
            p_capex = round(surf * 0.22, 1)
            p_cofin = round(p_capex * 0.30, 1)
            p_mwh = round(surf * 0.09, 1)
            fe_ch = 227.0 if chauf == "Gaz naturel" else (324.0 if chauf == "Fioul" else 55.0)
            p_ges = round((p_mwh * fe_ch) / 1000.0, 1)
            p_opex = -2.0
            p_rebond = 10.0
            p_note = f"Calcul paramétrique sur {surf:.0f} m² ({chauf})."

        elif "paramétrique flotte" in sel_fam:
            pc1, pc2 = st.columns(2)
            nb_veh = pc1.number_input("Nombre de véhicules concernés", min_value=1, value=5, step=1, key=f"pv_{d['id']}")
            km_an = pc2.number_input("Kilométrage moyen par véhicule (km/an)", min_value=1000, value=20000, step=2000, key=f"pkm_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({nb_veh} véh., {km_an} km/an)"
            p_capex = round(nb_veh * 38.0, 1)
            p_cofin = round(nb_veh * 5.0, 1)
            p_ges = round((nb_veh * km_an * 0.15) / 1000.0, 1)
            p_opex = round(-nb_veh * 1.5, 1)
            p_rebond = 15.0
            p_note = f"Renouvellement bas-carbone de {nb_veh} véhicules."

        elif "paramétrique salariés" in sel_fam:
            pc1, pc2, pc3 = st.columns(3)
            nb_sal = pc1.number_input("Personnes concernées", min_value=1, value=25, step=5, key=f"psal_{d['id']}")
            j_tt = pc2.slider("Jours / semaine", 1, 5, 2, key=f"pj_{d['id']}")
            dist_ar = pc3.number_input("Distance domicile-travail A/R (km)", min_value=2.0, value=30.0, step=5.0, key=f"pdist_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({nb_sal} pers., {j_tt}j/sem)"
            p_capex = round(nb_sal * 0.6, 1)
            p_ges = round((nb_sal * j_tt * 45 * dist_ar * 0.18) / 1000.0, 1)
            p_opex = round(-nb_sal * 0.2, 1)
            p_mwh = round(nb_sal * j_tt * 0.3, 1)
            p_rebond = 20.0
            p_note = "Réduction trajets avec prudence effet rebond 20 %."

        elif "paramétrique MWh" in sel_fam:
            pc1, pc2 = st.columns(2)
            conso_c = pc1.number_input("Consommation ciblée (MWh/an)", min_value=10.0, value=800.0, step=50.0, key=f"pmwh_{d['id']}")
            gain_p = pc2.slider("Gain d'efficacité visé (%)", 5, 60, 25, key=f"pgp_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} (-{gain_p}% sur {conso_c:.0f} MWh)"
            p_mwh = round(conso_c * (gain_p / 100.0), 1)
            p_capex = round(p_mwh * 1.1, 1)
            p_cofin = round(p_capex * 0.25, 1)
            p_ges = round((p_mwh * 160.0) / 1000.0, 1)
            p_opex = 2.0
            p_rebond = 8.0
            p_note = "Gain énergétique équipements / LED / régulation."

        elif "paramétrique achats" in sel_fam:
            pc1, pc2 = st.columns(2)
            ach_k = pc1.number_input("Volume d'achats ciblé (k€/an)", min_value=10.0, value=500.0, step=50.0, key=f"pack_{d['id']}")
            red_a = pc2.slider("Réduction d'empreinte visée (%)", 5, 60, 25, key=f"pra_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} (-{red_a}% sur {ach_k:.0f} k€)"
            p_capex = round(ach_k * 0.08, 1)
            p_cofin = round(p_capex * 0.25, 1)
            p_ges = round((ach_k * 350.0 * (red_a / 100.0)) / 1000.0, 1)
            p_opex = round(ach_k * 0.01, 1)
            p_rebond = 10.0
            p_note = "Substitution matières, achats durables ou réemploi."

        elif "forfait ajustable" in sel_fam:
            p_nom = sel_fam.split(" (")[0]
            p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond = 1500.0, 600.0, 20.0, 350.0, 300.0, 15.0
            p_note = "Forfait territorial ajustable selon étude."

        with st.form(f"form_dec_{d['id']}"):
            st.caption("Valeurs pré-calculées selon vos paramètres ci-dessus (modifiables librement avant validation) :")
            f_nom = st.text_input("Intitulé de la décision", value=p_nom, placeholder="Saisir l'intitulé...")
            c1, c2, c3 = st.columns(3)
            f_capex = c1.number_input("CAPEX brut (k€)", min_value=0.0, value=float(p_capex), step=10.0)
            f_cofin = c1.number_input("Aides / subventions / CEE (k€)", min_value=0.0, value=float(p_cofin), step=10.0)
            f_opex = c2.number_input("Var. OPEX hors énergie (k€/an, '-' = économie)", value=float(p_opex), step=2.0)
            f_rebond = c2.slider("Prudence / effet rebond (%)", 0.0, 60.0, float(p_rebond), 5.0)
            f_ges = c3.number_input("GES évités bruts (tCO2e/an)", min_value=0.0, value=float(p_ges), step=5.0)
            f_mwh = c3.number_input("Gain énergie (MWh/an)", min_value=0.0, value=float(p_mwh), step=10.0)
            f_note = st.text_input("Hypothèse ou commentaire", value=p_note)
            if st.form_submit_button("Ajouter cette décision au dossier"):
                d["decisions_liste"].append({
                    "nom": f_nom.strip() or sel_fam,
                    "type_decision": sel_fam,
                    "capex_brut_ke": f_capex,
                    "cofinancements_verts_ke": f_cofin,
                    "opex_annuel_var_ke": f_opex,
                    "ges_evites_projet_t": f_ges,
                    "gain_energie_mwh": f_mwh,
                    "effet_rebond_pct": f_rebond,
                    "note": f_note.strip(),
                })
                st.rerun()

        if d["decisions_liste"]:
            st.markdown("#### Décisions actives dans le dossier")
            st.dataframe(pd.DataFrame(d["decisions_liste"]), use_container_width=True)
            bd1, bd2 = st.columns([1, 3])
            if bd1.button("Supprimer la dernière décision", key=f"del1_{d['id']}"):
                d["decisions_liste"].pop()
                st.rerun()
            if bd2.button("Vider toutes les décisions", key=f"delall_{d['id']}"):
                d["decisions_liste"] = []
                st.rerun()

        st.markdown("---")
        st.markdown("#### Objectif de réduction & Compensation encadrée")
        o1, o2 = st.columns(2)
        with o1:
            d["objectif_reduction_ges_pct"] = st.slider("Objectif de réduction GES à l'horizon (%)", 0.0, 90.0, float(d["objectif_reduction_ges_pct"]), 1.0, key=f"obj_{d['id']}")
            d["cout_compensation_eur_t"] = st.number_input("Prix de référence compensation (€/tCO2e)", min_value=0.0, value=float(d["cout_compensation_eur_t"]), step=5.0, key=f"pco_{d['id']}")
            d["compensation_active"] = st.checkbox("Activer une compensation budgétée dans la trajectoire", value=bool(d["compensation_active"]), key=f"ca_{d['id']}")
        with o2:
            if d["compensation_active"]:
                d["part_compensee_objectif_pct"] = st.slider("Part des émissions résiduelles compensée (%)", 0.0, 100.0, float(d["part_compensee_objectif_pct"]), 1.0, key=f"pcp_{d['id']}")
                d["qualite_compensation_ok"] = st.checkbox("Critères de qualité, additionnalité & traçabilité vérifiés", value=bool(d["qualite_compensation_ok"]), key=f"qco_{d['id']}")
                if st.button("Viser la neutralité (100 % du résiduel)", key=f"bneut_{d['id']}"):
                    d["part_compensee_objectif_pct"] = 100.0
                    st.rerun()

    # -------------------------------------------------------------------------
    # ONGLET 3 : NORMES, MANQUEMENTS PRÉCIS & RISQUES
    # -------------------------------------------------------------------------
    with t3:
        st.subheader("Contrôle précis des normes, manquements & risques")
        st.info(f"**Cadres de référence ({d['profil_entite']}) :** {PROFILS_ENTITE[d['profil_entite']]['cadre_type']}")
        choix_r = ["Oui", "Partiel", "Non", "Non applicable"]

        for k_reg, meta in NORMES.items():
            st.markdown("---")
            rc1, rc2 = st.columns([2.2, 1.0])
            rc1.markdown(f"**{meta['label']}**")
            cur_v = str(d.get(k_reg, "Partiel"))
            d[k_reg] = rc2.selectbox(f"Statut {k_reg}", choix_r, index=choix_r.index(cur_v) if cur_v in choix_r else 1, label_visibility="collapsed", key=f"sr_{k_reg}_{d['id']}")
            st.caption(f"Ce que recouvre cette norme : {meta['desc']}")

            if d[k_reg] in ("Partiel", "Non"):
                prev_m = d["reg_manquements"].get(k_reg, [])
                d["reg_manquements"][k_reg] = st.multiselect(
                    "Préciser ce qui n'est pas fait / les manquements constatés :",
                    options=meta["manquements"],
                    default=[m for m in prev_m if m in meta["manquements"]],
                    key=f"mq_{k_reg}_{d['id']}",
                )
                rk1, rk2, rk3 = st.columns(3)
                rk1.error(f"**Risque juridique :** {meta['juridique']}")
                rk2.warning(f"**Risque économique :** {meta['economique']}")
                rk3.info(f"**Risque environnemental :** {meta['environnemental']}")
            else:
                d["reg_manquements"][k_reg] = []

        st.markdown("---")
        st.markdown("#### Synthèse réglementaire")
        st.dataframe(pd.DataFrame(evaluer_dossier(d)["controles_reg"]), use_container_width=True)

    # -------------------------------------------------------------------------
    # ONGLET 4 : EMPRUNT, TRAJECTOIRES, 5 AXES, CONDITIONS, NOTE & AVIS
    # -------------------------------------------------------------------------
    with t4:
        st.subheader("Paramètres de financement (Emprunt vs Autofinancement)")
        f1, f2, f3 = st.columns(3)
        d["part_emprunt_pct"] = f1.slider("Part du CAPEX net financée par emprunt (%)", 0.0, 100.0, float(d["part_emprunt_pct"]), 5.0, key=f"fe_{d['id']}")
        d["duree_emprunt_ans"] = f2.number_input("Durée de l'emprunt (années)", 1, 25, int(d["duree_emprunt_ans"]), 1, key=f"fd_{d['id']}")
        d["taux_emprunt_pct"] = f3.number_input("Taux d'intérêt annuel (%)", 0.0, 12.0, float(d["taux_emprunt_pct"]), 0.25, key=f"ft_{d['id']}")

        b = evaluer_dossier(d)

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Note globale pondérée", f"{b['score_pondere']:.1f} / 100", f"{b['ecart_seuil']:+.1f} pt vs 65")
        k2.metric("Avis expert", b["statut"])
        k3.metric("CAPEX net / Annuité emprunt", f"{b['capex_net']:.0f} k€", f"{b['annuite_ke']:.1f} k€/an sur {b['duree_emp']} ans")
        k4.metric("Red Flags", str(len(b["red_flags"])))

        st.info(f"**Méthode de calcul de la note :** {b['explication_note']}")

        with st.expander("Comprendre la décomposition détaillée de la note / 100", expanded=False):
            dc1, dc2 = st.columns([1.15, 1.0])
            dc1.markdown("**1. Scores sur les 5 axes (Situation actuelle T0 vs Projetée)**")
            dc1.dataframe(pd.DataFrame(b["axes_5"]), use_container_width=True)

            df_pass = pd.DataFrame([
                {"Étape": "Base environnementale projetée (moyenne axes 1 à 4 + 4 pt)", "Points": f"{b['score_brut']:.1f}"},
                {"Étape": f"Retenue Red Flags ({len(b['red_flags'])} x -9 pt)", "Points": f"-{b['ret_rf']:.1f}"},
                {"Étape": f"Retenue Vigilances ({len(b['vigilances'])} x -2 pt, max -12)", "Points": f"-{b['ret_vig']:.1f}"},
                {"Étape": "Retenue Preuves non validées (-8 pt)", "Points": f"-{b['ret_prv']:.1f}"},
                {"Étape": "NOTE GLOBALE PONDÉRÉE FINALE", "Points": f"{b['score_pondere']:.1f} / 100"},
            ])
            dc2.markdown("**2. Passage à la note globale pondérée**")
            dc2.dataframe(df_pass, use_container_width=True)

        st.markdown("---")
        df_traj_idx = b["df_traj"].set_index("Période")
        g1, g2 = st.columns(2)
        with g1:
            st.subheader("Trajectoire Carbone (tCO2e / an)")
            cols_c = ["Tendanciel (tCO2e)", "Avec décisions (tCO2e)", "Objectif cible (tCO2e)"]
            if b["comp_active"]:
                cols_c.append("Résiduel final (tCO2e)")
            st.line_chart(df_traj_idx[cols_c])
        with g2:
            st.subheader("Trajectoire Économique (k€)")
            st.line_chart(df_traj_idx[["Trésorerie cumulée (k€)", "Économies / Coûts (k€)", "Apport + Emprunt (k€)"]])

        with st.expander("Voir le tableau chiffré année par année (Carbone + Emprunt / Économies / Trésorerie)"):
            st.dataframe(b["df_traj"], use_container_width=True)

        st.markdown("---")
        ax_col, cond_col = st.columns([1.15, 1.0])
        with ax_col:
            st.subheader("Profil sur les 5 axes — Situation actuelle (T0) vs Projetée")
            df_axes_chart = pd.DataFrame(b["axes_5"]).set_index("Axe")
            st.bar_chart(df_axes_chart)
        with cond_col:
            st.subheader("4 Conditions cumulatives, Red Flags & Vigilances")
            for c in b["conditions_liste"]:
                st.markdown(f"- {'✅' if c['validee'] else '❌'} **{c['libelle']}** — {c['detail']}")
            st.markdown("---")
            if b["red_flags"]:
                for rf in b["red_flags"]:
                    st.error(f"Red Flag : {rf}")
            else:
                st.success("Aucun Red Flag détecté.")
            for vg in b["vigilances"]:
                st.warning(f"Vigilance : {vg}")

        st.markdown("---")
        st.subheader("Textes modifiables & Livrables comité")
        if not str(d.get("diagnostic_editable") or "").strip():
            d["diagnostic_editable"] = b["diag_defaut"]
        if st.button("Régénérer le diagnostic", key=f"rg_d_{d['id']}"):
            d["diagnostic_editable"] = b["diag_defaut"]
            st.rerun()
        d["diagnostic_editable"] = st.text_area("1. Diagnostic environnemental (modifiable)", value=str(d["diagnostic_editable"]), height=130, key=f"ta_d_{d['id']}")

        if not str(d.get("recommandations_editables") or "").strip():
            d["recommandations_editables"] = b["recos_defaut"]
        if st.button("Régénérer les recommandations & leviers", key=f"rg_r_{d['id']}"):
            d["recommandations_editables"] = b["recos_defaut"]
            st.rerun()
        d["recommandations_editables"] = st.text_area("2. Recommandations & leviers financiers (modifiable)", value=str(d["recommandations_editables"]), height=115, key=f"ta_r_{d['id']}")

        b_fin = evaluer_dossier(d)
        if not str(d.get("avis_editable") or "").strip():
            d["avis_editable"] = b_fin["avis_defaut"]
        if st.button("Régénérer l'avis expert complet", key=f"rg_a_{d['id']}"):
            d["avis_editable"] = b_fin["avis_defaut"]
            st.rerun()
        d["avis_editable"] = st.text_area("3. Avis expert rédigé en amont du comité (modifiable)", value=str(d["avis_editable"]), height=200, key=f"ta_a_{d['id']}")

        b_exp = evaluer_dossier(d)
        slug = d["nom_cible"].lower().replace(" ", "_")
        ex1, ex2, ex3, ex4 = st.columns(4)
        ex1.download_button("Télécharger l'avis (.md)", data=b_exp["avis_retenu"].encode("utf-8"), file_name=f"avis_{slug}.md", mime="text/markdown")
        ex2.download_button("Exporter Excel (.xlsx)", data=build_excel_export(d, b_exp), file_name=f"archetype_vert_{slug}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        ex3.download_button("Télécharger TBI-RU (.html)", data=build_tbi_ru_html(d, b_exp).encode("utf-8"), file_name=f"TBI_RU_{slug}.html", mime="text/html")
        if ex4.button("Sauvegarder dans Supabase", key=f"sb_save_{d['id']}"):
            if save_vert_to_supabase(sb_client, d, b_exp):
                st.success("Dossier enregistré dans Supabase (archetype_vert).")
            else:
                st.warning("Supabase non configuré ou table absente : conservé en session locale.")
