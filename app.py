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
except ImportError:  # pragma: no cover
    create_client = None  # type: ignore

try:
    import plotly.graph_objects as go
except ImportError:  # pragma: no cover
    go = None  # type: ignore


NOM_SOLUTION = "Archétype Vert"
SIGNATURE_SOLUTION = "Mesurer la trajectoire environnementale. Éclairer les arbitrages, normes et compensations."
MENTION_IDENTITE = (
    "Archétype Vert — Audit environnemental rétrospectif, à date & prospectif "
    "(Collectivités, Entreprises & ESS / Associations) • Avis expert en amont du comité."
)
SEUIL_POSITIF = 65.0

PROFILS_ENTITE: Dict[str, Dict[str, Any]] = {
    "Entreprise (PME / ETI)": {
        "code_naf_type": "25.11Z / 62.02A / 16.23Z",
        "leviers_fin": "CEE, Aides ADEME / Régions, Prêts verts Bpifrance / bancaires, éco-bonifications",
        "cadre_type": "Taxonomie UE / DNSH, CSRD / ESRS simplifiée, Décret tertiaire, Audit/SME énergie, BACS",
    },
    "Collectivité territoriale": {
        "code_naf_type": "84.11Z (EPCI / Commune)",
        "leviers_fin": "Fonds Vert, ADEME, CEE, Prêts/dispositifs verts Banque des Territoires, Pacte fiscal / I4CE",
        "cadre_type": "SPASER / Budget Vert (I4CE), ZAN, Décret tertiaire (OPERAT), Décret BACS, Taxonomie / DNSH",
    },
    "Structure ESS / Association": {
        "code_naf_type": "88.99B / 85.42Z / 68.20B",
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

REFERENTIEL_REGLEMENTAIRE: Dict[str, Dict[str, Any]] = {
    "reg_decret_tertiaire": {
        "label": "Décret Tertiaire / OPERAT (bâtiments ≥ 1 000 m²)",
        "description": "Issu de la loi ELAN, il impose aux propriétaires et locataires de bâtiments tertiaires (publics ou privés) d'au moins 1 000 m² de réduire leur consommation d'énergie finale (-40 % en 2030, -50 % en 2040, -60 % en 2050 par rapport à une année de référence) et de déclarer leurs consommations chaque année sur la plateforme OPERAT (ADEME).",
        "manquements": [
            "Déclaration annuelle sur la plateforme OPERAT non effectuée",
            "Année de référence et niveau de consommation cible non définis",
            "Absence de plan d'action chiffré vers -40 % (2030)",
        ],
        "risque_juridique": "Mise en demeure (3 mois), amende administrative jusqu'à 7 500 € par bâtiment (personne morale) et publication sur site d'État (name & shame).",
        "risque_economique": "Dérive des charges d'énergie, perte d'éligibilité aux aides publiques (CEE bonifiés, Fonds Vert), décote de la valeur patrimoniale (actif échoué).",
        "risque_environnemental": "Maintien d'une forte intensité énergétique du bâti et retard cumulatif sur la trajectoire nationale bas-carbone (SNBC).",
    },
    "reg_audit_sme_energie": {
        "label": "Audit énergétique réglementaire / SME (ISO 50001)",
        "description": "Obligation issue de la directive européenne EED (renouvelée tous les 4 ans) pour les entreprises dépassant les seuils de consommation énergétique ou de taille (> 250 salariés ou > 50 M€ CA), sauf si elles disposent d'un Système de Management de l'Énergie certifié ISO 50001. Il vise à identifier les gisements d'économies d'énergie sur les bâtiments, procédés et transports.",
        "manquements": [
            "Audit énergétique réglementaire non réalisé ou expiré (> 4 ans)",
            "Périmètre couvert inférieur à 80 % de la facture énergétique",
            "Absence de suivi des recommandations de l'audit",
        ],
        "risque_juridique": "Sanction administrative pouvant atteindre 2 % du chiffre d'affaires HT (4 % en cas de récidive) selon le Code de l'énergie.",
        "risque_economique": "Gisements d'économies d'énergie rapides (10 à 20 %) non identifiés, hausse de l'exposition à la volatilité des tarifs.",
        "risque_environnemental": "Surconsommations invisibles sur les procédés, auxiliaires et usages thermiques.",
    },
    "reg_decret_bacs": {
        "label": "Décret BACS (pilotage & régulation CVC / GTB)",
        "description": "Impose l'installation d'un système d'automatisation et de contrôle des bâtiments (GTB de classe A ou B) pour piloter le chauffage, la climatisation et la ventilation dans les bâtiments tertiaires équipés de systèmes de puissance > 290 kW (échéance 2025) et > 70 kW (échéance 2027), sauf justification d'un temps de retour > 10 ans.",
        "manquements": [
            "Système d'automatisation et de contrôle (GTB classe A/B) absent sur équipements concernés",
            "Absence d'inspection périodique ou de suivi des dérives de régulation",
            "Pas d'étude technico-économique justifiant une dérogation (ROI > 10 ans)",
        ],
        "risque_juridique": "Non-conformité réglementaire lors des contrôles et perte de justification en cas de contentieux bailleur/preneur.",
        "risque_economique": "Perte de 15 à 25 % d'économies d'exploitation faciles sur le chauffage/climatisation et surcoûts de maintenance.",
        "risque_environnemental": "Fonctionnement inutile des équipements CVC hors plages d'occupation (gaspillage énergétique continu).",
    },
    "reg_taxonomie_dnsh": {
        "label": "Taxonomie européenne & principe DNSH",
        "description": "Classification européenne définissant les activités économiques durables. Le principe DNSH (« Do No Significant Harm » — ne pas causer de préjudice important) exige qu'un projet qui réduit le CO2 ne dégrade pas les autres objectifs environnementaux (eau, économie circulaire, pollution, biodiversité). Il conditionne l'accès à de nombreux financements verts.",
        "manquements": [
            "Critères d'alignement technique non documentés pour les investissements",
            "Principe DNSH (eau, biodiversité, déchets, pollution) non vérifié",
            "Absence de preuves fournisseurs / fiches techniques",
        ],
        "risque_juridique": "Requalification possible d'allégations environnementales (risque de greenwashing / directive européenne EmpCo).",
        "risque_economique": "Accès dégradé aux financements verts (prêts bonifiés Bpifrance/CDC, banques, subventions européennes/Fonds Vert).",
        "risque_environnemental": "Risque de transfert de pollution (réduire le CO2 tout en dégradant l'eau, les sols ou la circularité).",
    },
    "reg_cadre_specifique": {
        "label": "Cadre profil (Budget Vert I4CE/SPASER, CSRD/VSME ou ESUS/ODD)",
        "description": "Référentiel de gouvernance propre au statut : Annexe Budget Vert (obligatoire pour les collectivités > 3 500 hab.) et SPASER (achats responsables) pour les collectivités ; reporting CSRD ou standard volontaire PME (VSME) pour les entreprises ; agrément ESUS et alignement ODD pour les structures ESS / associations.",
        "manquements": [
            "Annexe Budget Vert / SPASER ou reporting extra-financier (CSRD/VSME) non structuré",
            "Absence d'indicateurs de suivi partagés en gouvernance / comité",
            "Données environnementales non reliées au budget ou aux achats",
        ],
        "risque_juridique": "Défaut d'annexe obligatoire (collectivités > 3 500 hab. pour le Budget Vert / seuils CSRD pour les grandes entreprises).",
        "risque_economique": "Perte de compétitivité dans les appels d'offres publics/privés exigeant des critères RSE/carbone.",
        "risque_environnemental": "Pilotage déconnecté des arbitrages financiers réels, rendant la transition déclarative plutôt qu'opérationnelle.",
    },
}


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


def default_dossiers_vert() -> List[Dict[str, Any]]:
    return [
        {
            "id": "vert-pme-sans-bilan",
            "nom_cible": "SAS Armor Matériaux & Énergie",
            "profil_entite": "Entreprise (PME / ETI)",
            "code_postal": "22000",
            "code_naf": "25.11Z",
            "methode_saisie": "3. Estimation à partir des factures / données d'activité",
            "contexte_projet": "Audit d'une PME sans bilan GES préalable : estimation depuis les factures ou la comptabilité, décisions paramétriques et financement par emprunt.",
            "activer_retrospectif": True,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 680.0,
            "ges_retro_n1_t": 635.0,
            "taux_evol_activite_pct": 4.0,
            "est_elec_mwh": 650.0,
            "est_gaz_mwh": 700.0,
            "est_carburant_l": 35000.0,
            "est_achats_ke": 1200.0,
            "fe_elec_kg_mwh": 55.0,
            "fe_gaz_kg_mwh": 227.0,
            "fe_carburant_kg_l": 2.7,
            "fe_achats_kg_ke": 280.0,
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
            "compensation_active": False,
            "part_compensee_objectif_pct": 0.0,
            "cout_compensation_eur_t": 45.0,
            "qualite_compensation_ok": True,
            "reg_decret_tertiaire": "Partiel",
            "reg_audit_sme_energie": "Partiel",
            "reg_decret_bacs": "Non applicable",
            "reg_taxonomie_dnsh": "Partiel",
            "reg_cadre_specifique": "Partiel",
            "reg_manquements": {
                "reg_decret_tertiaire": ["Absence de plan d'action chiffré vers -40 % (2030)"],
                "reg_audit_sme_energie": ["Absence de suivi des recommandations de l'audit"],
            },
            "nb_red_flags_manuels": 0,
            "nb_vigilances_manuelles": 0,
            "diagnostic_editable": "",
            "recommandations_editables": "",
            "avis_editable": "",
        },
        {
            "id": "vert-coll-mobilite",
            "nom_cible": "Agglomération — Arbitrage Mobilité & Transition",
            "profil_entite": "Collectivité territoriale",
            "code_postal": "35000",
            "code_naf": "84.11Z",
            "methode_saisie": "1. Bilan GES existant (diagnostiqueur)",
            "contexte_projet": "Arbitrage d'investissement public et trajectoire territoriale (mobilité, rénovation du patrimoine public et Budget Vert).",
            "activer_retrospectif": True,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 14200.0,
            "ges_retro_n1_t": 13550.0,
            "taux_evol_activite_pct": -2.0,
            "est_elec_mwh": 14000.0,
            "est_gaz_mwh": 12200.0,
            "est_carburant_l": 420000.0,
            "est_achats_ke": 8500.0,
            "fe_elec_kg_mwh": 55.0,
            "fe_gaz_kg_mwh": 227.0,
            "fe_carburant_kg_l": 2.7,
            "fe_achats_kg_ke": 280.0,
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
            "cout_compensation_eur_t": 45.0,
            "qualite_compensation_ok": True,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Oui",
            "reg_decret_bacs": "Partiel",
            "reg_taxonomie_dnsh": "Oui",
            "reg_cadre_specifique": "Oui",
            "reg_manquements": {
                "reg_decret_bacs": ["Absence d'inspection périodique ou de suivi des dérives de régulation"],
            },
            "nb_red_flags_manuels": 0,
            "nb_vigilances_manuelles": 0,
            "diagnostic_editable": "",
            "recommandations_editables": "",
            "avis_editable": "",
        },
        {
            "id": "vert-ess-diagnostic",
            "nom_cible": "SCIC Tiers-Lieu & Réemploi Solidaire",
            "profil_entite": "Structure ESS / Association",
            "code_postal": "44000",
            "code_naf": "68.20B",
            "methode_saisie": "2. Import des comptes (CSV / Excel / FEC)",
            "contexte_projet": "Diagnostic à date et suivi des objectifs pour un tiers-lieu en cours de structuration.",
            "activer_retrospectif": True,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 480.0,
            "ges_retro_n1_t": 440.0,
            "taux_evol_activite_pct": -3.0,
            "est_elec_mwh": 480.0,
            "est_gaz_mwh": 360.0,
            "est_carburant_l": 12000.0,
            "est_achats_ke": 450.0,
            "fe_elec_kg_mwh": 55.0,
            "fe_gaz_kg_mwh": 227.0,
            "fe_carburant_kg_l": 2.7,
            "fe_achats_kg_ke": 280.0,
            "ges_brut_t0_t": 420.0,
            "energie_t0_mwh": 840.0,
            "prix_energie_eur_mwh": 140.0,
            "part_verte_depenses_pct": 72.0,
            "dette_thermique_ke": 680.0,
            "taux_valorisation_dechets_pct": 82.0,
            "sobriete_fonciere_pct": 95.0,
            "preuves_validees": True,
            "horizon_ans": 5,
            "part_emprunt_pct": 60.0,
            "duree_emprunt_ans": 7,
            "taux_emprunt_pct": 3.0,
            "decisions_liste": [],
            "objectif_reduction_ges_pct": 25.0,
            "compensation_active": False,
            "part_compensee_objectif_pct": 0.0,
            "cout_compensation_eur_t": 40.0,
            "qualite_compensation_ok": True,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Non applicable",
            "reg_decret_bacs": "Partiel",
            "reg_taxonomie_dnsh": "Oui",
            "reg_cadre_specifique": "Oui",
            "reg_manquements": {},
            "nb_red_flags_manuels": 0,
            "nb_vigilances_manuelles": 0,
            "diagnostic_editable": "",
            "recommandations_editables": "",
            "avis_editable": "",
        },
    ]


def load_vert_from_supabase(client: Any) -> Optional[List[Dict[str, Any]]]:
    if client is None:
        return None
    try:
        resp = client.table("archetype_vert").select("*").execute()
        rows = getattr(resp, "data", None)
        if not rows:
            return None
        dossiers: List[Dict[str, Any]] = []
        for r in rows:
            p = r.get("payload")
            if isinstance(p, dict) and p.get("nom_cible"):
                p["id"] = str(r.get("id", p.get("id", f"v-{len(dossiers)+1}")))
                p["profil_entite"] = normalize_profil(p.get("profil_entite", ""))
                if "decisions_liste" not in p or not isinstance(p["decisions_liste"], list):
                    p["decisions_liste"] = []
                if "reg_manquements" not in p or not isinstance(p["reg_manquements"], dict):
                    p["reg_manquements"] = {}
                p.setdefault("part_emprunt_pct", 70.0)
                p.setdefault("duree_emprunt_ans", 7)
                p.setdefault("taux_emprunt_pct", 3.5)
                p.setdefault("methode_saisie", "1. Bilan GES existant (diagnostiqueur)")
                dossiers.append(p)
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


def analyser_fichier_comptable(uploaded_file: Any) -> Tuple[Optional[pd.DataFrame], float, str]:
    try:
        name = str(uploaded_file.name).lower()
        if name.endswith(".xlsx") or name.endswith(".xls"):
            df = pd.read_excel(uploaded_file)
        else:
            raw = uploaded_file.getvalue().decode("utf-8", errors="replace")
            sep = "\t" if "\t" in raw[:500] else (";" if ";" in raw[:500] else ",")
            df = pd.read_csv(io.StringIO(raw), sep=sep)
    except Exception as exc:
        return None, 0.0, f"Impossible de lire le fichier ({exc}). Vérifiez le format CSV ou Excel."

    if df.empty:
        return None, 0.0, "Le fichier importé est vide."

    col_compte = None
    col_montant = None
    for c in df.columns:
        cl = str(c).strip().lower()
        if col_compte is None and any(k in cl for k in ("comptenum", "compte", "racine", "pcg", "numero")):
            col_compte = c
        if col_montant is None and any(k in cl for k in ("debit", "montant", "solde", "charge", "depense", "valeur", "ht")):
            col_montant = c

    if col_compte is None or col_montant is None:
        return (
            None,
            0.0,
            "Colonnes non reconnues automatiquement. Assurez-vous d'avoir une colonne 'Compte' (ou 'CompteNum') et une colonne 'Montant' (ou 'Debit'/'Solde').",
        )

    work = df[[col_compte, col_montant]].copy()
    work["compte_str"] = work[col_compte].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    work["montant_num"] = (
        work[col_montant]
        .astype(str)
        .str.replace(" ", "", regex=False)
        .str.replace("\u00a0", "", regex=False)
        .str.replace(",", ".", regex=False)
    )
    work["montant_num"] = pd.to_numeric(work["montant_num"], errors="coerce").fillna(0.0).abs()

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
                "Ratio monétaire indicatif (kgCO2e/k€)": fe_kg_ke,
                "GES estimés (tCO2e)": ges_t,
            })

    if not lignes_res:
        return None, 0.0, "Aucune racine de charge/investissement reconnue (601, 602, 604, 6061, 611, 615, 624, 625, 21x)."

    return pd.DataFrame(lignes_res), round(total_ges_t, 1), ""


def render_bandeau_bleu(dossier: Dict[str, Any], bilan: Optional[Dict[str, Any]] = None) -> None:
    nom = html.escape(str(dossier.get("nom_cible", "Dossier")))
    profil = html.escape(str(dossier.get("profil_entite", "Entreprise (PME / ETI)")))
    naf = html.escape(str(dossier.get("code_naf", "")))
    cp = html.escape(str(dossier.get("code_postal", "")))

    badge_droite = ""
    if bilan is not None:
        score = float(bilan["score_pondere"])
        ecart = float(bilan["ecart_seuil"])
        statut = html.escape(str(bilan["statut"]))
        badge_droite = (
            f'<div style="background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.35); '
            f'border-radius: 10px; padding: 10px 16px; text-align: right; min-width: 185px;">'
            f'<div style="font-size: 22px; font-weight: 800; color: #ffffff; line-height: 1.1;">{score:.1f} / 100</div>'
            f'<div style="font-size: 11.5px; color: #dbeafe; margin-top: 2px;">Écart seuil : <strong>{ecart:+.1f} pt</strong></div>'
            f'<div style="font-size: 11.5px; font-weight: 700; color: #ffffff; margin-top: 4px;">Avis expert : {statut}</div>'
            f'</div>'
        )

    bandeau_html = (
        f'<div style="background: linear-gradient(120deg, #0f294a 0%, #1d4ed8 58%, #2563eb 100%); '
        f'color: #ffffff; padding: 18px 22px; border-radius: 12px; margin-bottom: 16px; '
        f'box-shadow: 0 6px 18px rgba(15, 41, 74, 0.16); display: flex; justify-content: space-between; '
        f'align-items: center; gap: 16px; flex-wrap: wrap;">'
        f'<div style="flex: 1; min-width: 260px;">'
        f'<div style="font-size: 11px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; '
        f'color: #bfdbfe;">{html.escape(NOM_SOLUTION)} • TRAJECTOIRE CARBONE &amp; ÉCONOMIQUE, NORMES &amp; NEUTRALITÉ</div>'
        f'<div style="font-size: 22px; font-weight: 800; margin: 4px 0 4px 0; color: #ffffff;">'
        f'{nom} <span style="font-size: 14px; font-weight: 500; color: #dbeafe;">({profil})</span></div>'
        f'<div style="font-size: 12px; font-style: italic; color: #eff6ff; margin-bottom: 6px;">'
        f'{html.escape(SIGNATURE_SOLUTION)}</div>'
        f'<div style="font-size: 12px; color: #dbeafe;">'
        f'NAF : <strong style="color:#ffffff;">{naf}</strong> • '
        f'CP : <strong style="color:#ffffff;">{cp}</strong> • '
        f'Seuil avis global : <strong style="color:#ffffff;">{SEUIL_POSITIF:.0f}/100</strong></div>'
        f'</div>'
        f'{badge_droite}'
        f'</div>'
    )
    st.markdown(bandeau_html, unsafe_allow_html=True)


def estimer_ges_activite(dossier: Dict[str, Any]) -> float:
    ges_kg = (
        max(0.0, float(dossier.get("est_elec_mwh", 0.0))) * max(0.0, float(dossier.get("fe_elec_kg_mwh", 55.0)))
        + max(0.0, float(dossier.get("est_gaz_mwh", 0.0))) * max(0.0, float(dossier.get("fe_gaz_kg_mwh", 227.0)))
        + max(0.0, float(dossier.get("est_carburant_l", 0.0))) * max(0.0, float(dossier.get("fe_carburant_kg_l", 2.7)))
        + max(0.0, float(dossier.get("est_achats_ke", 0.0))) * max(0.0, float(dossier.get("fe_achats_kg_ke", 280.0)))
    )
    return round(ges_kg / 1000.0, 1)


def calculer_annuite_emprunt(capital_ke: float, taux_pct: float, duree_ans: int) -> float:
    if capital_ke <= 0 or duree_ans <= 0:
        return 0.0
    r = max(0.0, taux_pct) / 100.0
    if r == 0.0:
        return round(capital_ke / float(duree_ans), 1)
    annuite = capital_ke * (r / (1.0 - (1.0 + r) ** (-duree_ans)))
    return round(annuite, 1)


def consolider_decisions(dossier: Dict[str, Any]) -> Dict[str, Any]:
    liste = dossier.get("decisions_liste", [])
    if not isinstance(liste, list):
        liste = []

    capex_brut = 0.0
    cofin_verts = 0.0
    opex_var_annuel = 0.0
    ges_evites_brut = 0.0
    ges_evites_net = 0.0
    gain_energie_mwh = 0.0

    for dec in liste:
        cb = max(0.0, float(dec.get("capex_brut_ke", 0.0)))
        cf = min(cb, max(0.0, float(dec.get("cofinancements_verts_ke", 0.0))))
        ov = float(dec.get("opex_annuel_var_ke", 0.0))
        geb = float(dec.get("ges_evites_projet_t", 0.0))
        rebond = min(80.0, max(0.0, float(dec.get("effet_rebond_pct", 0.0))))
        facteur_real = 1.0 - (rebond / 100.0)
        gmwh = float(dec.get("gain_energie_mwh", 0.0))

        capex_brut += cb
        cofin_verts += cf
        opex_var_annuel += ov
        ges_evites_brut += geb
        ges_evites_net += geb * facteur_real
        gain_energie_mwh += gmwh * facteur_real

    capex_net = round(capex_brut - cofin_verts, 1)
    return {
        "nb_decisions": len(liste),
        "capex_brut": round(capex_brut, 1),
        "cofin_verts": round(cofin_verts, 1),
        "capex_net": capex_net,
        "opex_var_annuel": round(opex_var_annuel, 1),
        "ges_evites_brut": round(ges_evites_brut, 1),
        "ges_evites_net": round(ges_evites_net, 1),
        "gain_energie_mwh": round(gain_energie_mwh, 1),
    }


def calculer_vert(dossier: Dict[str, Any]) -> Dict[str, Any]:
    ges_n3 = max(0.0, float(dossier.get("ges_retro_n3_t", 0.0)))
    ges_n1 = max(0.0, float(dossier.get("ges_retro_n1_t", 0.0)))
    var_ges_retro_pct = round(((ges_n1 - ges_n3) / ges_n3) * 100.0, 1) if ges_n3 > 0 else 0.0

    ges_t0 = max(0.0, float(dossier.get("ges_brut_t0_t", 0.0)))
    energie_t0 = max(0.0, float(dossier.get("energie_t0_mwh", 0.0)))
    prix_mwh = max(0.0, float(dossier.get("prix_energie_eur_mwh", 130.0)))
    facture_energie_t0_ke = round((energie_t0 * prix_mwh) / 1000.0, 1)

    horizon = max(1, int(dossier.get("horizon_ans", 5)))
    cons = consolider_decisions(dossier)

    gain_energie_opex_ke = round((cons["gain_energie_mwh"] * prix_mwh) / 1000.0, 1)
    opex_total_var_ke = round(cons["opex_var_annuel"] - gain_energie_opex_ke, 1)
    economie_opex_annuelle_ke = round(max(0.0, -opex_total_var_ke), 1)
    retour_financier_ans = round(cons["capex_net"] / economie_opex_annuelle_ke, 1) if economie_opex_annuelle_ke > 0 and cons["capex_net"] > 0 else 0.0

    part_emprunt = min(100.0, max(0.0, float(dossier.get("part_emprunt_pct", 70.0))))
    duree_emprunt = max(1, int(dossier.get("duree_emprunt_ans", 7)))
    taux_emprunt = max(0.0, float(dossier.get("taux_emprunt_pct", 3.5)))
    montant_emprunte_ke = round(cons["capex_net"] * (part_emprunt / 100.0), 1)
    autofinancement_ke = round(cons["capex_net"] - montant_emprunte_ke, 1)
    annuite_emprunt_ke = calculer_annuite_emprunt(montant_emprunte_ke, taux_emprunt, duree_emprunt)

    ges_cumules_evites = cons["ges_evites_net"] * horizon
    cout_abattement_eur_t = round((cons["capex_net"] * 1000.0) / ges_cumules_evites, 0) if ges_cumules_evites > 0 and cons["capex_net"] > 0 else 0.0

    obj_red_pct = float(dossier.get("objectif_reduction_ges_pct", 30.0))
    ges_cible_horizon_t = round(max(0.0, ges_t0 * (1.0 - obj_red_pct / 100.0)), 1)
    ges_projete_apres_reduction_t = round(max(0.0, ges_t0 - cons["ges_evites_net"]), 1)
    reduction_reelle_pct = round((cons["ges_evites_net"] / ges_t0) * 100.0, 1) if ges_t0 > 0 else 0.0

    cout_comp_t = max(0.0, float(dossier.get("cout_compensation_eur_t", 45.0)))
    tonnes_pour_neutralite_t = ges_projete_apres_reduction_t
    cout_annuel_neutralite_ke = round((tonnes_pour_neutralite_t * cout_comp_t) / 1000.0, 1)

    comp_active = bool(dossier.get("compensation_active", False))
    part_comp_pct = float(dossier.get("part_compensee_objectif_pct", 0.0)) if comp_active else 0.0
    tonnes_compensees_t = round(ges_projete_apres_reduction_t * (part_comp_pct / 100.0), 1) if comp_active else 0.0
    cout_annuel_comp_ke = round((tonnes_compensees_t * cout_comp_t) / 1000.0, 1)
    ges_residuel_final_t = round(max(0.0, ges_projete_apres_reduction_t - tonnes_compensees_t), 1)

    return {
        "var_ges_retro_pct": var_ges_retro_pct,
        "ges_t0": ges_t0,
        "energie_t0": energie_t0,
        "facture_energie_t0_ke": facture_energie_t0_ke,
        "horizon": horizon,
        "nb_decisions": cons["nb_decisions"],
        "capex_brut": cons["capex_brut"],
        "cofin_verts": cons["cofin_verts"],
        "capex_net_ke": cons["capex_net"],
        "montant_emprunte_ke": montant_emprunte_ke,
        "autofinancement_ke": autofinancement_ke,
        "annuite_emprunt_ke": annuite_emprunt_ke,
        "duree_emprunt_ans": duree_emprunt,
        "ges_evites_brut": cons["ges_evites_brut"],
        "ges_evites": cons["ges_evites_net"],
        "gain_mwh": cons["gain_energie_mwh"],
        "gain_energie_opex_ke": gain_energie_opex_ke,
        "opex_total_var_ke": opex_total_var_ke,
        "economie_opex_annuelle_ke": economie_opex_annuelle_ke,
        "retour_financier_ans": retour_financier_ans,
        "cout_abattement_eur_t": cout_abattement_eur_t,
        "obj_red_pct": obj_red_pct,
        "ges_cible_horizon_t": ges_cible_horizon_t,
        "ges_projete_apres_reduction_t": ges_projete_apres_reduction_t,
        "reduction_reelle_pct": reduction_reelle_pct,
        "tonnes_pour_neutralite_t": tonnes_pour_neutralite_t,
        "cout_annuel_neutralite_ke": cout_annuel_neutralite_ke,
        "comp_active": comp_active,
        "part_comp_pct": part_comp_pct,
        "tonnes_compensees_t": tonnes_compensees_t,
        "cout_annuel_comp_ke": cout_annuel_comp_ke,
        "ges_residuel_final_t": ges_residuel_final_t,
    }


def construire_trajectoire_df(dossier: Dict[str, Any], calc: Dict[str, Any]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    ges_t0 = calc["ges_t0"]
    horizon = calc["horizon"]

    ges_n3 = max(0.0, float(dossier.get("ges_retro_n3_t", ges_t0)))
    ges_n1 = max(0.0, float(dossier.get("ges_retro_n1_t", ges_t0)))
    ges_n2 = round((ges_n3 + ges_n1) / 2.0, 1)
    for label, val in [("N-3", ges_n3), ("N-2", ges_n2), ("N-1", ges_n1)]:
        rows.append({
            "Période": label,
            "Phase": "Rétrospectif",
            "GES Tendanciel / Historique (tCO2e)": round(val, 1),
            "GES avec décisions (tCO2e)": round(val, 1),
            "GES résiduel final (tCO2e)": round(val, 1),
            "Objectif cible (tCO2e)": None,
            "Autofinancement + Emprunt (k€)": 0.0,
            "Économies / Coûts exploitation (k€)": 0.0,
            "Trésorerie cumulée (k€)": 0.0,
        })

    rows.append({
        "Période": "T0",
        "Phase": "État des lieux",
        "GES Tendanciel / Historique (tCO2e)": round(ges_t0, 1),
        "GES avec décisions (tCO2e)": round(ges_t0, 1),
        "GES résiduel final (tCO2e)": round(ges_t0, 1),
        "Objectif cible (tCO2e)": round(ges_t0, 1),
        "Autofinancement + Emprunt (k€)": 0.0,
        "Économies / Coûts exploitation (k€)": 0.0,
        "Trésorerie cumulée (k€)": 0.0,
    })

    solde_cumule = 0.0
    ramp_years = min(2, horizon)
    for y in range(1, horizon + 1):
        frac_dec = min(1.0, y / float(ramp_years)) if calc["nb_decisions"] > 0 else 0.0
        ges_dec = round(max(0.0, ges_t0 - calc["ges_evites"] * frac_dec), 1)
        comp_y = round(ges_dec * (calc["part_comp_pct"] / 100.0), 1) if calc["comp_active"] else 0.0
        ges_res = round(max(0.0, ges_dec - comp_y), 1)
        obj_y = round(ges_t0 - (ges_t0 - calc["ges_cible_horizon_t"]) * (y / float(horizon)), 1)

        apport_y = calc["autofinancement_ke"] if y == 1 else 0.0
        annuite_y = calc["annuite_emprunt_ke"] if y <= calc["duree_emprunt_ans"] else 0.0
        sortie_invest_y = round(apport_y + annuite_y, 1)

        cout_comp_y = round((comp_y * float(dossier.get("cout_compensation_eur_t", 45.0))) / 1000.0, 1) if calc["comp_active"] else 0.0
        flux_exploit_y = round(-calc["opex_total_var_ke"] * frac_dec - cout_comp_y, 1)
        solde_cumule = round(solde_cumule - sortie_invest_y + flux_exploit_y, 1)

        rows.append({
            "Période": f"T+{y}",
            "Phase": "Projection",
            "GES Tendanciel / Historique (tCO2e)": round(ges_t0, 1),
            "GES avec décisions (tCO2e)": ges_dec,
            "GES résiduel final (tCO2e)": ges_res,
            "Objectif cible (tCO2e)": obj_y,
            "Autofinancement + Emprunt (k€)": sortie_invest_y,
            "Économies / Coûts exploitation (k€)": flux_exploit_y,
            "Trésorerie cumulée (k€)": solde_cumule,
        })

    return pd.DataFrame(rows)


def render_trajectoire_carbone_chart(df_traj: pd.DataFrame, comp_active: bool) -> None:
    if go is not None:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=df_traj["Période"],
            y=df_traj["GES Tendanciel / Historique (tCO2e)"],
            mode="lines+markers",
            name="Historique / Tendanciel",
            line=dict(color="#94a3b8", dash="dot", width=2),
        ))
        if comp_active:
            fig.add_trace(go.Scatter(
                x=df_traj["Période"],
                y=df_traj["GES résiduel final (tCO2e)"],
                mode="lines+markers",
                name="Résiduel après compensation",
                fill="tozeroy",
                fillcolor="rgba(16,185,129,0.12)",
                line=dict(color="#059669", dash="dashdot", width=2.2),
            ))
        fig.add_trace(go.Scatter(
            x=df_traj["Période"],
            y=df_traj["GES avec décisions (tCO2e)"],
            mode="lines+markers",
            name="Trajectoire avec décisions" + ("" if comp_active else " (= résiduel)"),
            fill=None if comp_active else "tozeroy",
            fillcolor=None if comp_active else "rgba(29,78,216,0.08)",
            line=dict(color="#1d4ed8", width=3.2),
        ))
        fig.add_trace(go.Scatter(
            x=df_traj["Période"],
            y=df_traj["Objectif cible (tCO2e)"],
            mode="lines",
            name="Objectif cible",
            line=dict(color="#d97706", dash="dash", width=2),
        ))
        fig.update_layout(
            title="Trajectoire Carbone (tCO2e / an)",
            yaxis_title="tCO2e / an",
            height=380,
            margin=dict(l=35, r=15, t=45, b=35),
            legend=dict(orientation="h", yanchor="bottom", y=-0.30, xanchor="left", x=0),
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.line_chart(df_traj.set_index("Période")[["GES Tendanciel / Historique (tCO2e)", "GES avec décisions (tCO2e)"]])


def render_trajectoire_eco_chart(df_traj: pd.DataFrame) -> None:
    df_proj = df_traj[df_traj["Phase"].isin(["État des lieux", "Projection"])].copy()
    if go is not None:
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=df_proj["Période"],
            y=-df_proj["Autofinancement + Emprunt (k€)"],
            name="Apport + Annuités d'emprunt",
            marker_color="#ef4444",
            opacity=0.75,
        ))
        fig.add_trace(go.Bar(
            x=df_proj["Période"],
            y=df_proj["Économies / Coûts exploitation (k€)"],
            name="Économies / Coûts annuels",
            marker_color="#10b981",
            opacity=0.75,
        ))
        fig.add_trace(go.Scatter(
            x=df_proj["Période"],
            y=df_proj["Trésorerie cumulée (k€)"],
            mode="lines+markers",
            name="Trésorerie cumulée (k€)",
            line=dict(color="#0f294a", width=3),
        ))
        fig.add_hline(y=0, line_dash="dash", line_color="#64748b", annotation_text="Équilibre (0 k€)")
        fig.update_layout(
            title="Trajectoire Économique (k€ : Emprunt/Apport vs Économies)",
            yaxis_title="k€ (positif = gain, négatif = sortie)",
            barmode="relative",
            height=380,
            margin=dict(l=35, r=15, t=45, b=35),
            legend=dict(orientation="h", yanchor="bottom", y=-0.30, xanchor="left", x=0),
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.line_chart(df_proj.set_index("Période")[["Trésorerie cumulée (k€)"]])


def evaluer_vert_complet(dossier: Dict[str, Any]) -> Dict[str, Any]:
    calc = calculer_vert(dossier)
    red_flags_auto: List[str] = []
    vigilances_auto: List[str] = []
    controles_reg: List[Dict[str, str]] = []
    manquements_map = dossier.get("reg_manquements", {})
    if not isinstance(manquements_map, dict):
        manquements_map = {}

    nb_non_conf = 0
    nb_part = 0

    for key_reg, meta in REFERENTIEL_REGLEMENTAIRE.items():
        etat = str(dossier.get(key_reg, "Partiel"))
        manqs = manquements_map.get(key_reg, [])
        manqs_str = " ; ".join(manqs) if manqs else ("Aucun manquement coché" if etat in ("Oui", "Non applicable") else "Manquements à préciser")

        if etat == "Non":
            nb_non_conf += 1
            statut = "🚩 Non conforme"
            red_flags_auto.append(f"Non-conformité réglementaire : {meta['label']} ({manqs_str}).")
            risque_jur = meta["risque_juridique"]
            risque_eco = meta["risque_economique"]
            risque_env = meta["risque_environnemental"]
        elif etat == "Partiel":
            nb_part += 1
            statut = "⚠️ Partiel / En cours"
            vigilances_auto.append(f"Conformité partielle : {meta['label']} — {manqs_str}.")
            risque_jur = f"[Si non finalisé] {meta['risque_juridique']}"
            risque_eco = meta["risque_economique"]
            risque_env = meta["risque_environnemental"]
        elif etat == "Oui":
            statut = "✅ Conforme"
            risque_jur = "Maîtrisé (maintien de la veille)."
            risque_eco = "Éligibilité aides préservée."
            risque_env = "Trajectoire conforme."
        else:
            statut = "ℹ️ Non applicable"
            risque_jur = "Sans objet sur le périmètre actuel."
            risque_eco = "Sans objet."
            risque_env = "Sans objet."

        controles_reg.append({
            "Exigence réglementaire": meta["label"],
            "État": etat,
            "Statut": statut,
            "Manquements identifiés": manqs_str,
            "Risque juridique / sanction": risque_jur,
            "Risque économique": risque_eco,
            "Risque environnemental": risque_env,
        })

    dette_th = float(dossier.get("dette_thermique_ke", 0.0))
    part_verte = float(dossier.get("part_verte_depenses_pct", 0.0))

    if dette_th > 800.0 and part_verte < 40.0:
        red_flags_auto.append("Dette thermique importante sans part verte suffisante dans les investissements.")

    if calc["reduction_reelle_pct"] + 2.0 < calc["obj_red_pct"]:
        vigilances_auto.append(
            f"Réduction réelle projetée ({calc['reduction_reelle_pct']:.1f} %) en retrait de l'objectif ({calc['obj_red_pct']:.0f} %)."
        )

    if calc["comp_active"]:
        if not bool(dossier.get("qualite_compensation_ok", True)):
            red_flags_auto.append("Compensation envisagée sans critères de qualité / additionnalité / traçabilité validés.")
        if calc["part_comp_pct"] > 25.0 and calc["reduction_reelle_pct"] < 15.0:
            red_flags_auto.append(
                f"Recours excessif à la compensation ({calc['part_comp_pct']:.0f} %) avec faible réduction à la source ({calc['reduction_reelle_pct']:.1f} %)."
            )
        elif calc["part_comp_pct"] > 15.0:
            vigilances_auto.append(
                f"Part de compensation significative ({calc['part_comp_pct']:.0f} %) : vérifier le budget annuel ({calc['cout_annuel_comp_ke']:.1f} k€/an)."
            )

    preuves_ok = bool(dossier.get("preuves_validees", True))
    nb_rf_total = len(red_flags_auto) + int(dossier.get("nb_red_flags_manuels", 0))
    nb_vig_total = len(vigilances_auto) + int(dossier.get("nb_vigilances_manuelles", 0))

    axe_carbone_t0 = max(25.0, min(85.0, 52.0 - calc["var_ges_retro_pct"] * 0.6))
    axe_carbone_proj = max(
        25.0,
        min(
            95.0,
            axe_carbone_t0
            + calc["reduction_reelle_pct"] * 0.9
            - (10.0 if calc["comp_active"] and calc["part_comp_pct"] > 25.0 and calc["reduction_reelle_pct"] < 15.0 else 0.0),
        ),
    )

    axe_energie_t0 = max(25.0, min(85.0, 58.0 + part_verte * 0.25 - (12.0 if dette_th > 1500.0 else (6.0 if dette_th > 600.0 else 0.0))))
    gain_e_pct = (calc["gain_mwh"] / calc["energie_t0"] * 100.0) if calc["energie_t0"] > 0 else 0.0
    axe_energie_proj = max(25.0, min(95.0, axe_energie_t0 + gain_e_pct * 0.85))

    axe_ress_t0 = max(
        25.0,
        min(90.0, 0.5 * float(dossier.get("taux_valorisation_dechets_pct", 50.0)) + 0.35 * float(dossier.get("sobriete_fonciere_pct", 60.0)) + 10.0),
    )
    bonus_ress = 8.0 if any(k in str(d.get("type_decision", "")).lower() for d in dossier.get("decisions_liste", []) for k in ("circulaire", "réemploi", "foncier", "achats")) else 0.0
    axe_ress_proj = min(95.0, axe_ress_t0 + bonus_ress)

    axe_normes_t0 = max(20.0, 90.0 - nb_non_conf * 20.0 - nb_part * 8.0)
    axe_normes_proj = min(95.0, axe_normes_t0 + (6.0 if calc["nb_decisions"] > 0 and nb_non_conf == 0 else 0.0))

    axe_preuves_t0 = 82.0 if preuves_ok else 45.0
    axe_preuves_proj = 85.0 if preuves_ok else 52.0

    score_brut = round((axe_carbone_proj + axe_energie_proj + axe_ress_proj + axe_normes_proj) / 4.0 + 4.0, 1)
    score_brut = min(94.0, max(35.0, score_brut))

    retenue_preuves = 0.0
