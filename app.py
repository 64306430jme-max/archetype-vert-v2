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

    # Financement : autofinancement + emprunt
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

        # Sortie financière investissement : apport en T+1 + annuité d'emprunt pendant la durée du prêt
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
        # Courbe bleue tracée au-dessus pour rester toujours parfaitement visible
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

    retenue_preuves = 0.0 if preuves_ok else 8.0
    retenue_rf = round(nb_rf_total * 9.0, 1)
    retenue_vig = round(min(12.0, nb_vig_total * 2.0), 1)
    total_retenues = round(retenue_preuves + retenue_rf + retenue_vig, 1)

    score_pondere = round(max(0.0, min(100.0, score_brut - total_retenues)), 1)
    ecart_seuil = round(score_pondere - SEUIL_POSITIF, 1)

    explication_note = (
        f"Note globale pondérée (et non une moyenne simple des axes) : base environnementale projetée {score_brut:.1f}/100 "
        f"- retenues ciblées {total_retenues:.1f} pt (Red Flags : -{retenue_rf:.1f}, vigilances : -{retenue_vig:.1f}, "
        f"preuves : -{retenue_preuves:.1f}) = {score_pondere:.1f}/100."
    )

    conditions_liste = [
        {
            "libelle": f"Note globale pondérée supérieure ou égale à {SEUIL_POSITIF:.0f}/100",
            "validee": score_pondere >= SEUIL_POSITIF,
            "detail": f"{score_pondere:.1f}/100 ({ecart_seuil:+.1f} pt vs seuil)",
        },
        {
            "libelle": "Absence de Red Flag environnemental ou réglementaire bloquant",
            "validee": nb_rf_total == 0,
            "detail": "Aucun Red Flag bloquant" if nb_rf_total == 0 else f"{nb_rf_total} Red Flag(s) détecté(s)",
        },
        {
            "libelle": "Cohérence de la trajectoire, des décisions et de la compensation",
            "validee": (not calc["comp_active"] or calc["part_comp_pct"] <= 25.0 or calc["reduction_reelle_pct"] >= 15.0),
            "detail": f"{calc['nb_decisions']} décision(s) | GES évités nets : {calc['ges_evites']:.0f} t/an ({calc['reduction_reelle_pct']:.1f} %)",
        },
        {
            "libelle": "Pièces justificatives environnementales & réglementaires validées",
            "validee": preuves_ok,
            "detail": "Socle probant validé" if preuves_ok else "Données indicatives / à consolider",
        },
    ]

    toutes_ok = all(c["validee"] for c in conditions_liste)
    if toutes_ok and nb_vig_total <= 1:
        statut = "Positif"
    elif score_pondere >= SEUIL_POSITIF and nb_rf_total == 0 and preuves_ok:
        statut = "Positif sous condition"
    elif score_pondere >= 45.0:
        statut = "Vigilance / À renforcer"
    else:
        statut = "Défavorable / À revoir"

    axes = [
        "Carbone & Trajectoire",
        "Énergie & Bâti",
        "Ressources & Déchets",
        "Conformité normes",
        "Preuves & Fiabilité",
    ]
    radar = {
        "axes": axes,
        "valeurs_t0": [
            round(axe_carbone_t0, 1),
            round(axe_energie_t0, 1),
            round(axe_ress_t0, 1),
            round(axe_normes_t0, 1),
            round(axe_preuves_t0, 1),
        ],
        "valeurs_projetees": [
            round(axe_carbone_proj, 1),
            round(axe_energie_proj, 1),
            round(axe_ress_proj, 1),
            round(axe_normes_proj, 1),
            round(axe_preuves_proj, 1),
        ],
    }

    profil = normalize_profil(dossier.get("profil_entite", ""))
    profil_info = PROFILS_ENTITE[profil]
    comp_resume = (
        f"Compensation active ({calc['part_comp_pct']:.0f} % -> {calc['tonnes_compensees_t']:.1f} t/an, "
        f"coût annuel {calc['cout_annuel_comp_ke']:.1f} k€/an, résiduel final {calc['ges_residuel_final_t']:.1f} t/an)."
        if calc["comp_active"]
        else f"Aucune compensation activée (pour atteindre la neutralité carbone : {calc['tonnes_pour_neutralite_t']:.1f} t/an à compenser, soit ~{calc['cout_annuel_neutralite_ke']:.1f} k€/an)."
    )

    diag_defaut = (
        f"- Profil : {profil} (NAF {dossier.get('code_naf', '')}).\n"
        f"- Historique & T0 : évolution rétrospective GES de {calc['var_ges_retro_pct']:+.1f} %, "
        f"émissions brutes T0 de {calc['ges_t0']:.0f} tCO2e/an et consommation énergétique de {calc['energie_t0']:.0f} MWh/an "
        f"(facture estimée à {calc['facture_energie_t0_ke']:.0f} k€/an) ; dette thermique estimée à {dette_th:.0f} k€.\n"
        f"- Projection ({calc['horizon']} ans, {calc['nb_decisions']} décision(s)) : CAPEX net {calc['capex_net_ke']:.0f} k€ "
        f"(autofinancement {calc['autofinancement_ke']:.0f} k€, emprunt {calc['montant_emprunte_ke']:.0f} k€ soit {calc['annuite_emprunt_ke']:.1f} k€/an sur {calc['duree_emprunt_ans']} ans), "
        f"GES évités nets {calc['ges_evites']:.0f} tCO2e/an ({calc['reduction_reelle_pct']:.1f} % vs objectif {calc['obj_red_pct']:.0f} %), "
        f"variation nette OPEX {calc['opex_total_var_ke']:+.1f} k€/an.\n"
        f"- Neutralité & Compensation : {comp_resume}"
    )

    recos_defaut = (
        f"- [Réduction avant compensation] Prioriser la sobriété et l'efficacité énergétique/opérationnelle avant toute compensation "
        f"| À court terme si non suivi : exposition aux hausses d'énergie/fluides et critiques de crédibilité "
        f"| Pour l'avis expert : condition de solidité de la trajectoire.\n"
        f"- [Leviers & financement] Mobiliser {profil_info['leviers_fin']} "
        f"| À court terme si non suivi : reste à charge CAPEX ou annuité d'emprunt plus élevés "
        f"| Pour l'avis expert : amélioration du ratio coût/impact.\n"
        f"- [Conformité & risques] Lever les manquements réglementaires identifiés ({profil_info['cadre_type']}) "
        f"| À court terme si non suivi : exposition aux sanctions juridiques et perte d'aides "
        f"| Pour l'avis expert : suivi périodique recommandé."
    )

    diag_retenu = str(dossier.get("diagnostic_editable") or "").strip() or diag_defaut
    recos_retenues = str(dossier.get("recommandations_editables") or "").strip() or recos_defaut
    rf_texte = " ; ".join(red_flags_auto) if red_flags_auto else "Aucun Red Flag automatique."
    vig_texte = " ; ".join(vigilances_auto) if vigilances_auto else "Points de vigilance contenus."

    avis_defaut = (
        f"{NOM_SOLUTION} — AVIS EXPERT ENVIRONNEMENTAL (EN AMONT DU COMITÉ)\n"
        f"Dossier : {dossier.get('nom_cible')} — Profil : {profil}\n"
        f"Orientation d'avis expert : « {statut} » — Note pondérée : {score_pondere:.1f}/100 "
        f"({ecart_seuil:+.1f} pt face au seuil positif de {SEUIL_POSITIF:.0f}/100).\n"
        f"Précision méthodologique : {explication_note}\n\n"
        f"1. Diagnostic environnemental, décisions et trajectoire :\n{diag_retenu}\n\n"
        f"2. Red Flags relevés : {rf_texte}\n"
        f"3. Points de vigilance : {vig_texte}\n\n"
        f"4. Recommandations et conséquences pour l'avis expert :\n{recos_retenues}\n\n"
        f"{MENTION_IDENTITE}"
    )
    avis_retenu = str(dossier.get("avis_editable") or "").strip() or avis_defaut

    return {
        "calc": calc,
        "trajectoire_df": construire_trajectoire_df(dossier, calc),
        "controles_reg": controles_reg,
        "red_flags_auto": red_flags_auto,
        "vigilances_auto": vigilances_auto,
        "nb_rf_total": nb_rf_total,
        "nb_vig_total": nb_vig_total,
        "score_pondere": score_pondere,
        "ecart_seuil": ecart_seuil,
        "explication_note": explication_note,
        "statut": statut,
        "conditions_liste": conditions_liste,
        "radar": radar,
        "diag_defaut": diag_defaut,
        "recos_defaut": recos_defaut,
        "avis_defaut": avis_defaut,
        "diag_retenu": diag_retenu,
        "recos_retenues": recos_retenues,
        "avis_retenu": avis_retenu,
    }


def build_radar_svg(radar: Dict[str, Any]) -> str:
    axes = radar["axes"]
    val_t0 = radar["valeurs_t0"]
    val_pr = radar["valeurs_projetees"]

    cx, cy, r_max = 285, 195, 105
    n = len(axes)
    pts_t0, pts_pr, elems = [], [], []

    for r_frac in (0.25, 0.5, 0.75, 1.0):
        ring = []
        for i in range(n):
            ang = -math.pi / 2 + (2 * math.pi * i / n)
            rr = r_max * r_frac
            ring.append(f"{cx + rr * math.cos(ang):.1f},{cy + rr * math.sin(ang):.1f}")
        elems.append(f'<polygon points="{" ".join(ring)}" fill="none" stroke="#e2e8f0" stroke-width="1.0" />')

    for i, axe in enumerate(axes):
        ang = -math.pi / 2 + (2 * math.pi * i / n)
        r0 = (max(0.0, min(100.0, val_t0[i])) / 100.0) * r_max
        rp = (max(0.0, min(100.0, val_pr[i])) / 100.0) * r_max

        x0, y0 = cx + r0 * math.cos(ang), cy + r0 * math.sin(ang)
        xp, yp = cx + rp * math.cos(ang), cy + rp * math.sin(ang)
        ex, ey = cx + r_max * math.cos(ang), cy + r_max * math.sin(ang)
        lx, ly = cx + (r_max + 24) * math.cos(ang), cy + (r_max + 24) * math.sin(ang)

        cos_a = math.cos(ang)
        if cos_a > 0.25:
            anchor = "start"
            lx += 4
        elif cos_a < -0.25:
            anchor = "end"
            lx -= 4
        else:
            anchor = "middle"

        pts_t0.append(f"{x0:.1f},{y0:.1f}")
        pts_pr.append(f"{xp:.1f},{yp:.1f}")

        elems.append(
            f'<line x1="{cx}" y1="{cy}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#cbd5e1" stroke-width="1" />'
            f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="10.5" font-weight="600" text-anchor="{anchor}" fill="#0f172a">'
            f'{html.escape(axe)} (T0:{val_t0[i]:.0f} → Proj:{val_pr[i]:.0f})</text>'
        )

    legende = (
        '<text x="20" y="20" font-size="11" fill="#64748b">- - Situation actuelle (T0)</text>'
        '<text x="220" y="20" font-size="11" fill="#1d4ed8" font-weight="700">— Situation projetée (avec décisions)</text>'
    )
    return (
        f'<svg viewBox="0 0 570 390" width="100%" height="375" xmlns="http://www.w3.org/2000/svg">'
        f'{legende}{"".join(elems)}'
        f'<polygon points="{" ".join(pts_t0)}" fill="rgba(100,116,139,0.12)" stroke="#64748b" stroke-width="1.8" stroke-dasharray="4,3" />'
        f'<polygon points="{" ".join(pts_pr)}" fill="rgba(29,78,216,0.22)" stroke="#1d4ed8" stroke-width="2.4" />'
        f'</svg>'
    )


def render_radar(radar: Dict[str, Any]) -> None:
    if go is not None:
        axes = radar["axes"]
        fig = go.Figure()
        fig.add_trace(go.Scatterpolar(
            r=radar["valeurs_t0"] + [radar["valeurs_t0"][0]],
            theta=axes + [axes[0]],
            fill="toself",
            fillcolor="rgba(100,116,139,0.12)",
            name="Situation actuelle (T0)",
            line=dict(color="#64748b", dash="dash", width=2),
        ))
        fig.add_trace(go.Scatterpolar(
            r=radar["valeurs_projetees"] + [radar["valeurs_projetees"][0]],
            theta=axes + [axes[0]],
            fill="toself",
            fillcolor="rgba(29,78,216,0.22)",
            name="Situation projetée (avec décisions)",
            line=dict(color="#1d4ed8", width=2.5),
        ))
        fig.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
            showlegend=True,
            height=380,
            margin=dict(l=65, r=65, t=35, b=35),
        )
        st.plotly_chart(fig, use_container_width=True)
        return
    st.markdown(build_radar_svg(radar), unsafe_allow_html=True)


def build_excel_vert(dossier: Dict[str, Any], bilan: Dict[str, Any]) -> bytes:
    calc = bilan["calc"]
    output = io.BytesIO()
    df_synth = pd.DataFrame([{
        "Solution": NOM_SOLUTION,
        "Dossier": dossier["nom_cible"],
        "Profil": dossier["profil_entite"],
        "Note pondérée (/100)": bilan["score_pondere"],
        "Seuil positif (/100)": SEUIL_POSITIF,
        "Avis expert": bilan["statut"],
        "GES T0 (tCO2e/an)": calc["ges_t0"],
        "GES évités nets (tCO2e/an)": calc["ges_evites"],
        "Reste à compenser pour neutralité (t/an)": calc["tonnes_pour_neutralite_t"],
        "Coût annuel neutralité (k€/an)": calc["cout_annuel_neutralite_ke"],
        "CAPEX net (k€)": calc["capex_net_ke"],
        "Autofinancement (k€)": calc["autofinancement_ke"],
        "Emprunt (k€)": calc["montant_emprunte_ke"],
        "Annuité emprunt (k€/an)": calc["annuite_emprunt_ke"],
        "Variation nette OPEX (k€/an)": calc["opex_total_var_ke"],
    }])
    df_dec = pd.DataFrame(dossier.get("decisions_liste", [])) if dossier.get("decisions_liste") else pd.DataFrame([{"Décision": "Aucune décision enregistrée"}])
    df_reg = pd.DataFrame(bilan["controles_reg"])
    df_avis = pd.DataFrame([{
        "Diagnostic": bilan["diag_retenu"],
        "Recommandations": bilan["recos_retenues"],
        "Avis expert complet": bilan["avis_retenu"],
    }])

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_synth.to_excel(writer, sheet_name="Synthese_Vert", index=False)
        bilan["trajectoire_df"].to_excel(writer, sheet_name="Trajectoire_Carbone_Eco", index=False)
        df_dec.to_excel(writer, sheet_name="Decisions", index=False)
        df_reg.to_excel(writer, sheet_name="Risques_Reglementaires", index=False)
        df_avis.to_excel(writer, sheet_name="Avis_Expert", index=False)
    output.seek(0)
    return output.getvalue()


def build_tbi_ru_vert_html(dossier: Dict[str, Any], bilan: Dict[str, Any]) -> str:
    calc = bilan["calc"]
    nom = html.escape(str(dossier["nom_cible"]))
    profil = html.escape(str(dossier["profil_entite"]))
    rows_reg = "".join(
        f"<tr><td><strong>{html.escape(r['Exigence réglementaire'])}</strong></td>"
        f"<td>{html.escape(r['Statut'])}</td>"
        f"<td>{html.escape(r['Manquements identifiés'])}</td>"
        f"<td>{html.escape(r['Risque juridique / sanction'])}</td>"
        f"<td>{html.escape(r['Risque économique'])}</td></tr>"
        for r in bilan["controles_reg"]
    )
    conds_html = "".join(
        f"<li><strong>{'✔' if c['validee'] else '✘'} {html.escape(c['libelle'])}</strong> — {html.escape(c['detail'])}</li>"
        for c in bilan["conditions_liste"]
    )
    avis_html = "<br><br>".join(
        html.escape(b).replace("\n", "<br>") for b in str(bilan["avis_retenu"]).split("\n\n")
    )
    radar_svg = build_radar_svg(bilan["radar"])

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>TBI-RU {html.escape(NOM_SOLUTION)} — {nom}</title>
<style>
  @page {{ size: A4; margin: 12mm; }}
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; margin: 0; padding: 20px; font-size: 11px; line-height: 1.4; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; gap: 16px; background: linear-gradient(120deg, #0f294a 0%, #1d4ed8 58%, #2563eb 100%); color: #fff; border-radius: 10px; padding: 15px 18px; margin-bottom: 14px; }}
  .brand {{ font-size: 10px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #bfdbfe; }}
  h1 {{ margin: 4px 0; font-size: 19px; color: #fff; }}
  .badge {{ background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.35); border-radius: 8px; padding: 9px 14px; text-align: right; min-width: 165px; }}
  .score-big {{ font-size: 22px; font-weight: 800; }}
  .note-expl {{ font-size: 10.5px; background: #f1f5f9; padding: 7px 10px; border-radius: 6px; margin-bottom: 12px; color: #334155; }}
  .grid-2 {{ display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 14px; margin-bottom: 14px; }}
  .box {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 12px; background: #f8fafc; margin-bottom: 12px; }}
  .box h2 {{ margin: 0 0 7px 0; font-size: 12px; text-transform: uppercase; color: #1e3a8a; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 10.5px; background: #fff; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px 6px; text-align: left; vertical-align: top; }}
  th {{ background: #e2e8f0; font-size: 10px; text-transform: uppercase; }}
  .footer {{ margin-top: 14px; padding-top: 8px; border-top: 1px solid #e2e8f0; font-size: 10px; color: #64748b; display: flex; justify-content: space-between; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <div class="brand">{html.escape(NOM_SOLUTION)} • TBI-RU TRAJECTOIRE CARBONE &amp; ÉCONOMIQUE, NORMES &amp; NEUTRALITÉ</div>
      <h1>{nom} <span style="font-weight:400; color:#dbeafe;">({profil})</span></h1>
      <div style="color:#dbeafe;">GES évités nets : <strong>{calc['ges_evites']:.0f} t/an</strong> • CAPEX net : <strong>{calc['capex_net_ke']:.0f} k€</strong> (Annuité {calc['annuite_emprunt_ke']:.1f} k€/an) • Neutralité : <strong>{calc['tonnes_pour_neutralite_t']:.1f} t/an ({calc['cout_annuel_neutralite_ke']:.1f} k€/an)</strong></div>
    </div>
    <div class="badge">
      <div class="score-big">{bilan['score_pondere']:.1f} / 100</div>
      <div>Écart seuil 65 : <strong>{bilan['ecart_seuil']:+.1f} pt</strong></div>
      <div style="font-weight:700; margin-top:3px;">Avis expert : {html.escape(bilan['statut'])}</div>
    </div>
  </div>

  <div class="note-expl">{html.escape(bilan['explication_note'])}</div>

  <div class="grid-2">
    <div class="box">
      <h2>Profil environnemental (Situation actuelle T0 vs Projetée)</h2>
      {radar_svg}
    </div>
    <div class="box">
      <h2>Conditions cumulatives</h2>
      <ul>{conds_html}</ul>
    </div>
  </div>

  <div class="box" style="background:#fff;">
    <h2>Matrice réglementaire : manquements &amp; risques</h2>
    <table>
      <thead><tr><th>Exigence</th><th>Statut</th><th>Manquements</th><th>Risque juridique</th><th>Risque économique</th></tr></thead>
      <tbody>{rows_reg}</tbody>
    </table>
  </div>

  <div class="box" style="background:#fff;">
    <h2>Avis expert rédigé (en amont du comité)</h2>
    <div>{avis_html}</div>
  </div>

  <div class="footer">
    <span>{html.escape(MENTION_IDENTITE)}</span>
    <span>Généré le {date.today().isoformat()} • Imprimer → Enregistrer en PDF</span>
  </div>
</body>
</html>"""


def ensure_state() -> None:
    if "dossiers_vert" not in st.session_state:
        sb = init_supabase_client()
        loaded = load_vert_from_supabase(sb)
        st.session_state.dossiers_vert = loaded if loaded else default_dossiers_vert()
    if "active_vert_id" not in st.session_state:
        st.session_state.active_vert_id = st.session_state.dossiers_vert[0]["id"]


def get_active_vert() -> Dict[str, Any]:
    for d in st.session_state.dossiers_vert:
        if d["id"] == st.session_state.active_vert_id:
            return d
    return st.session_state.dossiers_vert[0]


def render_sidebar() -> str:
    sb = init_supabase_client()
    st.sidebar.title(NOM_SOLUTION)
    st.sidebar.caption(SIGNATURE_SOLUTION)

    if sb is not None:
        st.sidebar.success("Connecté à Supabase Cloud")
    else:
        st.sidebar.info("Mode Démo Local actif")

    dossiers = st.session_state.dossiers_vert
    labels = {d["id"]: f"{d['nom_cible']}" for d in dossiers}
    sel = st.sidebar.selectbox(
        "Dossier actif",
        options=[d["id"] for d in dossiers],
        format_func=lambda x: labels.get(x, x),
        index=next((i for i, d in enumerate(dossiers) if d["id"] == st.session_state.active_vert_id), 0),
    )
    st.session_state.active_vert_id = sel

    vue = st.sidebar.radio(
        "Navigation",
        options=["Audit & Simulation", "Portefeuille multi-profils"],
    )

    with st.sidebar.expander("➕ Nouveau dossier Vert", expanded=False):
        with st.form("new_vert_form"):
            nom = st.text_input("Nom de la collectivité / entreprise / ESS", placeholder="Ex. Commune de Val-d'Ille")
            profil = st.selectbox("Profil d'entité", options=list(PROFILS_ENTITE.keys()))
            cp = st.text_input("Code postal", value="35000")
            submitted = st.form_submit_button("Créer le dossier")
            if submitted and nom.strip():
                p_info = PROFILS_ENTITE[profil]
                new_id = f"vert-{len(dossiers)+1}-{int(datetime.utcnow().timestamp())}"
                st.session_state.dossiers_vert.append({
                    "id": new_id,
                    "nom_cible": nom.strip(),
                    "profil_entite": profil,
                    "code_postal": cp.strip() or "35000",
                    "code_naf": p_info["code_naf_type"].split(" ")[0].strip(),
                    "methode_saisie": "3. Estimation à partir des factures / données d'activité",
                    "contexte_projet": "",
                    "activer_retrospectif": True,
                    "activer_etat_lieux": True,
                    "activer_projection": True,
                    "ges_retro_n3_t": 1200.0,
                    "ges_retro_n1_t": 1120.0,
                    "taux_evol_activite_pct": 0.0,
                    "est_elec_mwh": 500.0,
                    "est_gaz_mwh": 500.0,
                    "est_carburant_l": 15000.0,
                    "est_achats_ke": 600.0,
                    "fe_elec_kg_mwh": 55.0,
                    "fe_gaz_kg_mwh": 227.0,
                    "fe_carburant_kg_l": 2.7,
                    "fe_achats_kg_ke": 280.0,
                    "ges_brut_t0_t": 1100.0,
                    "energie_t0_mwh": 2200.0,
                    "prix_energie_eur_mwh": 130.0,
                    "part_verte_depenses_pct": 45.0,
                    "dette_thermique_ke": 500.0,
                    "taux_valorisation_dechets_pct": 60.0,
                    "sobriete_fonciere_pct": 75.0,
                    "preuves_validees": False,
                    "horizon_ans": 5,
                    "part_emprunt_pct": 70.0,
                    "duree_emprunt_ans": 7,
                    "taux_emprunt_pct": 3.5,
                    "decisions_liste": [],
                    "objectif_reduction_ges_pct": 30.0,
                    "compensation_active": False,
                    "part_compensee_objectif_pct": 0.0,
                    "cout_compensation_eur_t": 45.0,
                    "qualite_compensation_ok": True,
                    "reg_decret_tertiaire": "Partiel",
                    "reg_audit_sme_energie": "Partiel",
                    "reg_decret_bacs": "Partiel",
                    "reg_taxonomie_dnsh": "Partiel",
                    "reg_cadre_specifique": "Partiel",
                    "reg_manquements": {},
                    "nb_red_flags_manuels": 0,
                    "nb_vigilances_manuelles": 0,
                    "diagnostic_editable": "",
                    "recommandations_editables": "",
                    "avis_editable": "",
                })
                st.session_state.active_vert_id = new_id
                st.rerun()

    st.sidebar.divider()
    st.sidebar.caption(MENTION_IDENTITE)
    return vue


def render_portefeuille_vert() -> None:
    st.markdown(
        f'<div style="background: linear-gradient(120deg, #0f294a 0%, #1d4ed8 58%, #2563eb 100%); '
        f'color:#fff; padding:18px 22px; border-radius:12px; margin-bottom:16px;">'
        f'<div style="font-size:11px; font-weight:700; text-transform:uppercase; color:#bfdbfe;">{html.escape(NOM_SOLUTION)}</div>'
        f'<div style="font-size:22px; font-weight:800; margin:4px 0;">Portefeuille multi-profils (Collectivités, Entreprises &amp; ESS)</div>'
        f'<div style="font-size:12px; font-style:italic; color:#eff6ff;">{html.escape(SIGNATURE_SOLUTION)}</div></div>',
        unsafe_allow_html=True,
    )
    rows = []
    for d in st.session_state.dossiers_vert:
        b = evaluer_vert_complet(d)
        c = b["calc"]
        rows.append({
            "Dossier": d["nom_cible"],
            "Profil": d["profil_entite"],
            "Décisions": c["nb_decisions"],
            "GES T0 (t/an)": c["ges_t0"],
            "GES évités nets (t/an)": c["ges_evites"],
            "Reste neutralité (t/an)": c["tonnes_pour_neutralite_t"],
            "CAPEX net (k€)": c["capex_net_ke"],
            "Red Flags": b["nb_rf_total"],
            "Note pondérée (/100)": b["score_pondere"],
            "Avis expert": b["statut"],
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True)


def render_audit_vert(dossier: Dict[str, Any]) -> None:
    dossier["profil_entite"] = normalize_profil(dossier.get("profil_entite", ""))
    bilan_init = evaluer_vert_complet(dossier)
    render_bandeau_bleu(dossier, bilan_init)

    t1, t2, t3, t4 = st.tabs([
        "1. Données, Comptes & 3 Horizons",
        "2. Décisions par Profil & Neutralité",
        "3. Normes & Risques Réglementaires",
        "4. Trajectoires (Carbone & Éco) & Avis",
    ])

    # =========================================================================
    # ONGLET 1
    # =========================================================================
    with t1:
        st.subheader("Profil & méthode d'entrée des données environnementales")
        p_col1, p_col2, p_col3 = st.columns([1.4, 0.8, 0.8])
        with p_col1:
            profils = list(PROFILS_ENTITE.keys())
            idx_p = profils.index(dossier["profil_entite"]) if dossier["profil_entite"] in profils else 0
            dossier["profil_entite"] = st.selectbox("Profil d'entité", options=profils, index=idx_p, key=f"prof_{dossier['id']}")
        with p_col2:
            dossier["code_naf"] = st.text_input("Code NAF / Type", value=str(dossier["code_naf"]), key=f"vnaf_{dossier['id']}")
        with p_col3:
            dossier["preuves_validees"] = st.checkbox("Preuves / bilans validés", value=bool(dossier["preuves_validees"]), key=f"vprv_{dossier['id']}")

        methodes = [
            "1. Bilan GES existant (diagnostiqueur)",
            "2. Import des comptes (CSV / Excel / FEC)",
            "3. Estimation à partir des factures / données d'activité",
        ]
        cur_m = dossier.get("methode_saisie", methodes[2])
        idx_m = methodes.index(cur_m) if cur_m in methodes else 2
        dossier["methode_saisie"] = st.radio(
            "Comment souhaitez-vous alimenter le dossier ?",
            options=methodes,
            index=idx_m,
            horizontal=True,
            key=f"meth_{dossier['id']}",
        )

        # Bloc spécifique selon la méthode choisie
        if dossier["methode_saisie"] == methodes[1]:
            with st.container(border=True):
                st.markdown("**Import de votre balance comptable ou FEC (.csv / .xlsx)**")
                st.caption("Colonnes reconnues : 'Compte' (ou 'CompteNum') et 'Montant' (ou 'Debit'/'Solde'). Les comptes 6061, 601/602, 604/611, 624, 625 et 21x sont convertis automatiquement.")
                up_file = st.file_uploader("Télécharger un fichier comptable", type=["csv", "xlsx", "xls"], key=f"up_fec_{dossier['id']}")
                evol_c = st.slider("Évolution annuelle de l'activité sur les 3 dernières années (%) — pour calculer le rétrospectif", -15.0, 20.0, float(dossier.get("taux_evol_activite_pct", 0.0)), 1.0, key=f"ev_c_{dossier['id']}")
                dossier["taux_evol_activite_pct"] = evol_c
                if up_file is not None:
                    df_res, total_ges_fec, err_msg = analyser_fichier_comptable(up_file)
                    if err_msg:
                        st.error(err_msg)
                    elif df_res is not None:
                        st.dataframe(df_res, use_container_width=True, hide_index=True)
                        st.success(f"**Estimation comptable calculée : {total_ges_fec:.1f} tCO2e / an.**")
                        if st.button("Appliquer aux 3 horizons (Rétrospectif + T0 + Projection)", key=f"inj_fec_{dossier['id']}"):
                            dossier["ges_brut_t0_t"] = total_ges_fec
                            fact_n1 = 1.0 / (1.0 + evol_c / 100.0) if (1.0 + evol_c / 100.0) > 0.2 else 1.0
                            dossier["ges_retro_n1_t"] = round(total_ges_fec * fact_n1, 1)
                            dossier["ges_retro_n3_t"] = round(total_ges_fec * (fact_n1 ** 3), 1)
                            dossier["preuves_validees"] = False
                            st.rerun()

        elif dossier["methode_saisie"] == methodes[2]:
            with st.container(border=True):
                st.markdown("**Estimation rapide à partir des factures & données d'activité**")
                st.caption("Ordres de grandeur pré-remplis (ajustables avec la Base Empreinte® ADEME).")
                e1, e2, e3, e4 = st.columns(4)
                with e1:
                    dossier["est_elec_mwh"] = st.number_input("Électricité (MWh/an)", min_value=0.0, value=float(dossier.get("est_elec_mwh", 0.0)), step=25.0, key=f"emwh_{dossier['id']}")
                    dossier["fe_elec_kg_mwh"] = st.number_input("Facteur élec (kgCO2e/MWh)", min_value=0.0, value=float(dossier.get("fe_elec_kg_mwh", 55.0)), step=5.0, key=f"femwh_{dossier['id']}")
                with e2:
                    dossier["est_gaz_mwh"] = st.number_input("Gaz / fioul / chaleur (MWh/an)", min_value=0.0, value=float(dossier.get("est_gaz_mwh", 0.0)), step=25.0, key=f"gmwh_est_{dossier['id']}")
                    dossier["fe_gaz_kg_mwh"] = st.number_input("Facteur gaz/chaleur (kgCO2e/MWh)", min_value=0.0, value=float(dossier.get("fe_gaz_kg_mwh", 227.0)), step=5.0, key=f"fgmwh_{dossier['id']}")
                with e3:
                    dossier["est_carburant_l"] = st.number_input("Carburants véhicules (litres/an)", min_value=0.0, value=float(dossier.get("est_carburant_l", 0.0)), step=500.0, key=f"carb_{dossier['id']}")
                    dossier["fe_carburant_kg_l"] = st.number_input("Facteur carburant (kgCO2e/L)", min_value=0.0, value=float(dossier.get("fe_carburant_kg_l", 2.7)), step=0.1, format="%.2f", key=f"fcarb_{dossier['id']}")
                with e4:
                    dossier["est_achats_ke"] = st.number_input("Achats / matières / prestations (k€/an)", min_value=0.0, value=float(dossier.get("est_achats_ke", 0.0)), step=50.0, key=f"ach_est_{dossier['id']}")
                    dossier["fe_achats_kg_ke"] = st.number_input("Facteur achats indicatif (kgCO2e/k€)", min_value=0.0, value=float(dossier.get("fe_achats_kg_ke", 280.0)), step=20.0, key=f"fach_{dossier['id']}")

                evol_act = st.slider("Évolution annuelle moyenne de l'activité/factures sur 3 ans (%) — pour reconstituer le rétrospectif", -15.0, 20.0, float(dossier.get("taux_evol_activite_pct", 0.0)), 1.0, key=f"ev_m_{dossier['id']}")
                dossier["taux_evol_activite_pct"] = evol_act
                ges_est = estimer_ges_activite(dossier)
                energie_est = round(float(dossier["est_elec_mwh"]) + float(dossier["est_gaz_mwh"]), 1)
                st.write(f"**Estimation calculée :** **{ges_est:.1f} tCO2e/an** (et **{energie_est:.0f} MWh/an** d'énergie).")
                if st.button("Appliquer aux 3 horizons (Rétrospectif + T0 + Projection)", key=f"inj_ges_{dossier['id']}"):
                    dossier["ges_brut_t0_t"] = ges_est
                    if energie_est > 0:
                        dossier["energie_t0_mwh"] = energie_est
                    fact_n1 = 1.0 / (1.0 + evol_act / 100.0) if (1.0 + evol_act / 100.0) > 0.2 else 1.0
                    dossier["ges_retro_n1_t"] = round(ges_est * fact_n1, 1)
                    dossier["ges_retro_n3_t"] = round(ges_est * (fact_n1 ** 3), 1)
                    st.rerun()

        st.divider()
        st.markdown("#### Les 3 horizons consolidés (Rétrospectif • État des lieux T0 • Projection)")
        m_col1, m_col2, m_col3 = st.columns(3)
        with m_col1:
            st.markdown("**1. Rétrospectif (N-3 → N-1)**")
            dossier["ges_retro_n3_t"] = st.number_input("GES historiques N-3 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_retro_n3_t"]), step=20.0, key=f"gn3_{dossier['id']}")
            dossier["ges_retro_n1_t"] = st.number_input("GES historiques N-1 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_retro_n1_t"]), step=20.0, key=f"gn1_{dossier['id']}")
        with m_col2:
            st.markdown("**2. État des lieux à date (T0)**")
            dossier["ges_brut_t0_t"] = st.number_input("GES bruts retenus à date T0 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_brut_t0_t"]), step=20.0, key=f"gt0_{dossier['id']}")
            dossier["energie_t0_mwh"] = st.number_input("Consommation énergie T0 (MWh/an)", min_value=0.0, value=float(dossier["energie_t0_mwh"]), step=50.0, key=f"et0_{dossier['id']}")
            dossier["prix_energie_eur_mwh"] = st.number_input("Coût moyen énergie (€/MWh)", min_value=0.0, value=float(dossier["prix_energie_eur_mwh"]), step=5.0, key=f"pe_{dossier['id']}")
            dossier["dette_thermique_ke"] = st.number_input("Dette thermique / bâti à rénover (k€)", min_value=0.0, value=float(dossier["dette_thermique_ke"]), step=50.0, key=f"dt_{dossier['id']}")
        with m_col3:
            st.markdown("**3. Projection & Indicateurs terrain**")
            dossier["horizon_ans"] = st.number_input("Horizon de projection (années)", 1, 20, int(dossier["horizon_ans"]), 1, key=f"hor_{dossier['id']}")
            dossier["part_verte_depenses_pct"] = st.slider("Part verte des dépenses / investissements (%)", 0.0, 100.0, float(dossier["part_verte_depenses_pct"]), 1.0, key=f"pv_pct_{dossier['id']}")
            dossier["taux_valorisation_dechets_pct"] = st.slider("Valorisation déchets / circularité (%)", 0.0, 100.0, float(dossier["taux_valorisation_dechets_pct"]), 1.0, key=f"dec_{dossier['id']}")
            dossier["sobriete_fonciere_pct"] = st.slider("Sobriété foncière / réemploi bâti (%)", 0.0, 100.0, float(dossier["sobriete_fonciere_pct"]), 1.0, key=f"sob_{dossier['id']}")

        with st.expander("ℹ️ Où trouver les données (Dépenses vertes, Déchets, Sobriété foncière) ?", expanded=False):
            st.markdown(
                "- **Part des dépenses vertes :** Comptabilité analytique ou grand livre (part des achats/travaux `21x`, `60x`, `61x` dédiés à la rénovation, aux équipements sobres ou mobilités propres). Pour les collectivités (> 3 500 hab.), annexe **Budget Vert (I4CE)**.\n"
                "- **Valorisation des déchets :** Bilans annuels des prestataires de collecte (Veolia, Suez, Paprec...), **registre chronologique des déchets** obligatoire, **Trackdéchets** (déchets dangereux), ou **RPQS** pour les collectivités.\n"
                "- **Sobriété foncière :** Part des surfaces réhabilitées/réutilisées par rapport aux surfaces artificialisées neuves. Pour les collectivités, données publiques sur le **Portail national de l'artificialisation des sols** (Cerema) et PLU/SCoT."
            )

    # =========================================================================
    # ONGLET 2
    # =========================================================================
    with t2:
        calc_live = calculer_vert(dossier)
        st.subheader("Bilan en temps réel vers la neutralité carbone")
        n1, n2, n3, n4 = st.columns(4)
        n1.metric("Émissions initiales (T0)", f"{calc_live['ges_t0']:.0f} t/an")
        n2.metric("GES évités par vos décisions", f"-{calc_live['ges_evites']:.1f} t/an", f"-{calc_live['reduction_reelle_pct']:.1f} %")
        n3.metric("Reste à compenser (neutralité)", f"{calc_live['tonnes_pour_neutralite_t']:.1f} t/an")
        n4.metric("Coût annuel pour neutralité", f"{calc_live['cout_annuel_neutralite_ke']:.1f} k€/an", f"à {float(dossier.get('cout_compensation_eur_t', 45.0)):.0f} €/t")

        st.divider()
        st.subheader(f"Ajouter une décision adaptée au profil : {dossier['profil_entite']}")
        familles_profil = DECISIONS_PAR_PROFIL.get(dossier["profil_entite"], DECISIONS_PAR_PROFIL["Entreprise (PME / ETI)"])
        sel_fam = st.selectbox("Type de décision", options=familles_profil, key=f"sel_fam_{dossier['id']}")

        p_nom, p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond, p_note = "", 0.0, 0.0, 0.0, 0.0, 0.0, 10.0, ""

        if "paramétrique m²" in sel_fam:
            pc1, pc2 = st.columns(2)
            surf = pc1.number_input("Surface concernée (m²)", min_value=10.0, value=1000.0, step=100.0, key=f"p_surf_{dossier['id']}")
            chauf = pc2.selectbox("Énergie de chauffage actuelle", ["Gaz naturel", "Fioul", "Électricité"], key=f"p_chauf_{dossier['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({surf:.0f} m², {chauf})"
            p_capex = round(surf * 0.22, 1)
            p_cofin = round(p_capex * 0.30, 1)
            p_mwh = round(surf * 0.09, 1)
            fe_ch = 227.0 if chauf == "Gaz naturel" else (324.0 if chauf == "Fioul" else 55.0)
            p_ges = round((p_mwh * fe_ch) / 1000.0, 1)
            p_opex = -2.0
            p_rebond = 10.0
            p_note = f"Estimation paramétrique sur {surf:.0f} m² ({chauf})."

        elif "paramétrique flotte" in sel_fam:
            pc1, pc2 = st.columns(2)
            nb_veh = pc1.number_input("Nombre de véhicules concernés", min_value=1, value=5, step=1, key=f"p_veh_{dossier['id']}")
            km_an = pc2.number_input("Kilométrage annuel moyen / véhicule (km/an)", min_value=1000, value=20000, step=2000, key=f"p_km_{dossier['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({nb_veh} véh., {km_an:,} km/an)"
            p_capex = round(nb_veh * 38.0, 1)
            p_cofin = round(nb_veh * 5.0, 1)
            p_ges = round((nb_veh * km_an * 0.15) / 1000.0, 1)
            p_opex = round(-nb_veh * 1.5, 1)
            p_mwh = 0.0
            p_rebond = 15.0
            p_note = f"Passage à l'électrique / mobilité propre pour {nb_veh} véhicules."

        elif "paramétrique salariés" in sel_fam:
            pc1, pc2, pc3 = st.columns(3)
            nb_sal = pc1.number_input("Salariés / bénévoles concernés", min_value=1, value=25, step=5, key=f"p_sal_{dossier['id']}")
            j_tt = pc2.slider("Jours / semaine", 1, 5, 2, key=f"p_jtt_{dossier['id']}")
            dist_ar = pc3.number_input("Distance domicile-travail A/R moyenne (km)", min_value=2.0, value=30.0, step=5.0, key=f"p_dist_{dossier['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({nb_sal} pers., {j_tt}j/sem)"
            p_capex = round(nb_sal * 0.6, 1)
            p_cofin = 0.0
            p_ges = round((nb_sal * j_tt * 45 * dist_ar * 0.18) / 1000.0, 1)
            p_opex = round(-nb_sal * 0.2, 1)
            p_mwh = round(nb_sal * j_tt * 0.3, 1)
            p_rebond = 20.0
            p_note = "Baisse trajets avec prudence effet rebond 20 %."

        elif "paramétrique MWh" in sel_fam:
            pc1, pc2 = st.columns(2)
            conso_cible = pc1.number_input("Consommation énergétique ciblée (MWh/an)", min_value=10.0, value=800.0, step=50.0, key=f"p_mwhc_{dossier['id']}")
            gain_pct = pc2.slider("Gain d'efficacité attendu (%)", 5, 60, 25, key=f"p_gpct_{dossier['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} (-{gain_pct}% sur {conso_cible:.0f} MWh)"
            p_mwh = round(conso_cible * (gain_pct / 100.0), 1)
            p_capex = round(p_mwh * 1.1, 1)
            p_cofin = round(p_capex * 0.25, 1)
            p_ges = round((p_mwh * 160.0) / 1000.0, 1)
            p_opex = 2.0
            p_rebond = 8.0
            p_note = "Efficacité énergétique / pilotage / LED / équipements sobres."

        elif "paramétrique achats" in sel_fam:
            pc1, pc2 = st.columns(2)
            ach_ke = pc1.number_input("Volume d'achats / restauration concerné (k€/an)", min_value=10.0, value=500.0, step=50.0, key=f"p_achk_{dossier['id']}")
            red_ach = pc2.slider("Réduction d'empreinte visée (%)", 5, 60, 25, key=f"p_rach_{dossier['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} (-{red_ach}% sur {ach_ke:.0f} k€)"
            p_capex = round(ach_ke * 0.08, 1)
            p_cofin = round(p_capex * 0.25, 1)
            p_ges = round((ach_ke * 350.0 * (red_ach / 100.0)) / 1000.0, 1)
            p_opex = round(ach_ke * 0.01, 1)
            p_mwh = 0.0
            p_rebond = 10.0
            p_note = "Achats bas-carbone, bio/local ou filières réemploi."

        elif "forfait ajustable" in sel_fam:
            p_nom = sel_fam.split(" (")[0]
            p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond = 1500.0, 600.0, 20.0, 350.0, 300.0, 15.0
            p_note = "Ordre de grandeur ajustable selon l'étude de maîtrise d'œuvre."

        else:
            p_nom, p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond = "", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
            p_note = ""

        with st.form(f"add_dec_form_{dossier['id']}"):
            st.caption("Ajustez librement les chiffres pré-calculés si vous disposez de devis ou d'études plus fines.")
            d_nom = st.text_input("Intitulé de la décision", value=p_nom, placeholder="Ex. Changement chaudière, réorganisation logistique...")
            c1, c2, c3 = st.columns(3)
            with c1:
                d_capex = st.number_input("CAPEX brut / coût immédiat (k€)", min_value=0.0, value=float(p_capex), step=10.0)
                d_cofin = st.number_input("Aides / subventions / CEE (k€)", min_value=0.0, value=float(p_cofin), step=10.0)
            with c2:
                d_opex = st.number_input("Variation OPEX hors énergie (k€/an, '-' = économie)", value=float(p_opex), step=2.0)
                d_rebond = st.slider("Coefficient de prudence / effet rebond (%)", 0.0, 60.0, float(p_rebond), 5.0)
            with c3:
                d_ges = st.number_input("GES évités bruts (tCO2e/an)", min_value=0.0, value=float(p_ges), step=5.0)
                d_mwh = st.number_input("Gain d'énergie (MWh/an)", min_value=0.0, value=float(p_mwh), step=10.0)
            d_note = st.text_input("Hypothèse ou commentaire", value=p_note)
            if st.form_submit_button("Ajouter cette décision au dossier"):
                if not isinstance(dossier.get("decisions_liste"), list):
                    dossier["decisions_liste"] = []
                dossier["decisions_liste"].append({
                    "nom": d_nom.strip() or sel_fam,
                    "type_decision": sel_fam,
                    "capex_brut_ke": d_capex,
                    "cofinancements_verts_ke": d_cofin,
                    "opex_annuel_var_ke": d_opex,
                    "ges_evites_projet_t": d_ges,
                    "gain_energie_mwh": d_mwh,
                    "effet_rebond_pct": d_rebond,
                    "note": d_note.strip(),
                })
                st.rerun()

        liste_dec = dossier.get("decisions_liste", [])
        if liste_dec:
            st.markdown("#### Décisions actives dans le dossier")
            df_d = pd.DataFrame([{
                "Décision": x.get("nom", ""),
                "CAPEX brut (k€)": x.get("capex_brut_ke", 0.0),
                "Aides/CEE (k€)": x.get("cofinancements_verts_ke", 0.0),
                "Var. OPEX hors én. (k€/an)": x.get("opex_annuel_var_ke", 0.0),
                "GES évités bruts (t/an)": x.get("ges_evites_projet_t", 0.0),
                "Prudence (%)": x.get("effet_rebond_pct", 0.0),
                "Gain énergie (MWh/an)": x.get("gain_energie_mwh", 0.0),
            } for x in liste_dec])
            st.dataframe(df_d, use_container_width=True, hide_index=True)
            b_del1, b_del2 = st.columns([1, 3])
            with b_del1:
                if st.button("Supprimer la dernière", key=f"del_last_dec_{dossier['id']}"):
                    dossier["decisions_liste"].pop()
                    st.rerun()
            with b_del2:
                if st.button("Vider toutes les décisions", key=f"clear_dec_{dossier['id']}"):
                    dossier["decisions_liste"] = []
                    st.rerun()

        st.divider()
        st.markdown("#### Objectif de réduction & Compensation encadrée (sur le résiduel)")
        o1, o2 = st.columns(2)
        with o1:
            dossier["objectif_reduction_ges_pct"] = st.slider("Objectif de réduction des émissions à l'horizon (%)", 0.0, 90.0, float(dossier["objectif_reduction_ges_pct"]), 1.0, key=f"objg_{dossier['id']}")
            dossier["cout_compensation_eur_t"] = st.number_input("Prix de référence compensation (€ / tCO2e)", min_value=0.0, value=float(dossier["cout_compensation_eur_t"]), step=5.0, key=f"ccomp_{dossier['id']}")
            dossier["compensation_active"] = st.checkbox("Activer une compensation budgétée dans la trajectoire", value=bool(dossier["compensation_active"]), key=f"compa_{dossier['id']}")
        with o2:
            if dossier["compensation_active"]:
                dossier["part_compensee_objectif_pct"] = st.slider("Part des émissions résiduelles compensée (%)", 0.0, 100.0, float(dossier["part_compensee_objectif_pct"]), 1.0, key=f"pcomp_{dossier['id']}")
                dossier["qualite_compensation_ok"] = st.checkbox("Critères de qualité, additionnalité & traçabilité vérifiés (Label Bas-Carbone / Gold Standard)", value=bool(dossier["qualite_compensation_ok"]), key=f"qcomp_{dossier['id']}")
                if st.button("Viser la neutralité (compenser 100 % du résiduel)", key=f"btn_neut_{dossier['id']}"):
                    dossier["part_compensee_objectif_pct"] = 100.0
                    st.rerun()

    # =========================================================================
    # ONGLET 3
    # =========================================================================
    with t3:
        st.subheader("Normes, réglementations, manquements & risques")
        p_info = PROFILS_ENTITE[dossier["profil_entite"]]
        st.info(f"**Cadres de référence ({dossier['profil_entite']}) :** {p_info['cadre_type']}")

        if "reg_manquements" not in dossier or not isinstance(dossier["reg_manquements"], dict):
            dossier["reg_manquements"] = {}

        choix_reg = ["Oui", "Partiel", "Non", "Non applicable"]

        for key_reg, meta in REFERENTIEL_REGLEMENTAIRE.items():
            with st.container(border=True):
                rc1, rc2 = st.columns([2.2, 1.0])
                with rc1:
                    st.markdown(f"**{meta['label']}**")
                with rc2:
                    cur_val = str(dossier.get(key_reg, "Partiel"))
                    idx_r = choix_reg.index(cur_val) if cur_val in choix_reg else 1
                    dossier[key_reg] = st.selectbox("Statut", choix_reg, index=idx_r, label_visibility="collapsed", key=f"sel_{key_reg}_{dossier['id']}")

                st.caption(f"ℹ️ **Ce que recouvre cette norme :** {meta['description']}")

                if dossier[key_reg] in ("Partiel", "Non"):
                    cur_manqs = dossier["reg_manquements"].get(key_reg, [])
                    valid_defaults = [m for m in cur_manqs if m in meta["manquements"]]
                    dossier["reg_manquements"][key_reg] = st.multiselect(
                        "Préciser ce qui n'est pas fait / les manquements constatés :",
                        options=meta["manquements"],
                        default=valid_defaults,
                        key=f"manq_{key_reg}_{dossier['id']}",
                    )
                    rk1, rk2, rk3 = st.columns(3)
                    rk1.error(f"**Risque juridique :** {meta['risque_juridique']}")
                    rk2.warning(f"**Risque économique :** {meta['risque_economique']}")
                    rk3.info(f"**Risque environnemental :** {meta['risque_environnemental']}")
                else:
                    dossier["reg_manquements"][key_reg] = []

        st.markdown("#### Tableau récapitulatif des risques réglementaires")
        bilan_t3 = evaluer_vert_complet(dossier)
        st.dataframe(pd.DataFrame(bilan_t3["controles_reg"]), use_container_width=True, hide_index=True)

    # =========================================================================
    # ONGLET 4
    # =========================================================================
    with t4:
        st.subheader("Paramètres de financement de l'investissement (Emprunt vs Autofinancement)")
        f1, f2, f3 = st.columns(3)
        with f1:
            dossier["part_emprunt_pct"] = st.slider("Part du CAPEX net financée par emprunt (%)", 0.0, 100.0, float(dossier.get("part_emprunt_pct", 70.0)), 5.0, key=f"f_emp_{dossier['id']}")
        with f2:
            dossier["duree_emprunt_ans"] = st.number_input("Durée de l'emprunt (années)", 1, 25, int(dossier.get("duree_emprunt_ans", 7)), 1, key=f"f_dur_{dossier['id']}")
        with f3:
            dossier["taux_emprunt_pct"] = st.number_input("Taux d'intérêt annuel (%)", 0.0, 12.0, float(dossier.get("taux_emprunt_pct", 3.5)), 0.25, key=f"f_tx_{dossier['id']}")

        bilan = evaluer_vert_complet(dossier)
        calc = bilan["calc"]

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Note globale pondérée / 100", f"{bilan['score_pondere']:.1f} / 100", f"{bilan['ecart_seuil']:+.1f} vs 65")
        c2.metric("Avis expert (amont comité)", bilan["statut"])
        c3.metric("CAPEX net / Annuité emprunt", f"{calc['capex_net_ke']:.0f} k€", f"{calc['annuite_emprunt_ke']:.1f} k€/an sur {calc['duree_emprunt_ans']} ans")
        c4.metric("Red Flags totaux", str(bilan["nb_rf_total"]))

        st.info(f"**Pourquoi ce n'est pas une moyenne simple :** {bilan['explication_note']}")

        st.divider()
        st.subheader("Double trajectoire : Carbone & Économique (passé → présent → futur)")
        g_col1, g_col2 = st.columns(2)
        with g_col1:
            render_trajectoire_carbone_chart(bilan["trajectoire_df"], calc["comp_active"])
        with g_col2:
            render_trajectoire_eco_chart(bilan["trajectoire_df"])

        with st.expander("📊 Voir le tableau chiffré année par année (Carbone + Emprunt / Économies / Trésorerie)", expanded=False):
            st.dataframe(bilan["trajectoire_df"], use_container_width=True, hide_index=True)

        st.divider()
        col_r, col_f = st.columns([1.15, 1])
        with col_r:
            st.subheader("Profil environnemental — Situation actuelle (T0) vs Projetée")
            render_radar(bilan["radar"])
        with col_f:
            st.subheader("Conditions, Red Flags & Vigilances")
            for cond in bilan["conditions_liste"]:
                st.markdown(f"- {'✅' if cond['validee'] else '❌'} **{cond['libelle']}** — {cond['detail']}")
            st.markdown("---")
            if bilan["red_flags_auto"]:
                for rf in bilan["red_flags_auto"]:
                    st.markdown(f"- 🚩 {rf}")
            else:
                st.markdown("- ✅ Aucun Red Flag automatique.")
            if bilan["vigilances_auto"]:
                for vg in bilan["vigilances_auto"]:
                    st.markdown(f"- ⚠️ {vg}")

        st.divider()
        if not str(dossier.get("diagnostic_editable") or "").strip():
            dossier["diagnostic_editable"] = bilan["diag_defaut"]
        if st.button("Régénérer la base du diagnostic", key=f"vreg_d_{dossier['id']}"):
            dossier["diagnostic_editable"] = bilan["diag_defaut"]
            st.rerun()
        dossier["diagnostic_editable"] = st.text_area("Diagnostic environnemental (modifiable)", value=str(dossier["diagnostic_editable"]), height=150, key=f"vtxt_d_{dossier['id']}")

        if not str(dossier.get("recommandations_editables") or "").strip():
            dossier["recommandations_editables"] = bilan["recos_defaut"]
        if st.button("Régénérer la base des recommandations", key=f"vreg_r_{dossier['id']}"):
            dossier["recommandations_editables"] = bilan["recos_defaut"]
            st.rerun()
        dossier["recommandations_editables"] = st.text_area("Recommandations et leviers (modifiable)", value=str(dossier["recommandations_editables"]), height=140, key=f"vtxt_r_{dossier['id']}")

        bilan_fin = evaluer_vert_complet(dossier)
        if not str(dossier.get("avis_editable") or "").strip():
            dossier["avis_editable"] = bilan_fin["avis_defaut"]
        if st.button("Régénérer la base de l'avis expert", key=f"vreg_a_{dossier['id']}"):
            dossier["avis_editable"] = bilan_fin["avis_defaut"]
            st.rerun()
        dossier["avis_editable"] = st.text_area("Avis expert rédigé en amont du comité (modifiable)", value=str(dossier["avis_editable"]), height=240, key=f"vtxt_a_{dossier['id']}")

        bilan_exp = evaluer_vert_complet(dossier)
        b1, b2, b3, b4 = st.columns(4)
        with b1:
            st.download_button("Télécharger l'avis (.md)", data=bilan_exp["avis_retenu"].encode("utf-8"), file_name=f"archetype_vert_avis_{dossier['nom_cible'].lower().replace(' ', '_')}.md", mime="text/markdown")
        with b2:
            st.download_button("Exporter Excel (.xlsx)", data=build_excel_vert(dossier, bilan_exp), file_name=f"archetype_vert_{dossier['nom_cible'].lower().replace(' ', '_')}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        with b3:
            st.download_button("Télécharger TBI-RU (.html)", data=build_tbi_ru_vert_html(dossier, bilan_exp).encode("utf-8"), file_name=f"TBI_RU_VERT_{dossier['nom_cible'].lower().replace(' ', '_')}.html", mime="text/html")
        with b4:
            if st.button("Sauvegarder dans Supabase", key=f"sb_vert_{dossier['id']}"):
                sb = init_supabase_client()
                if save_vert_to_supabase(sb, dossier, bilan_exp):
                    st.success("Dossier enregistré dans Supabase (archetype_vert).")
                else:
                    st.warning("Supabase non configuré ou table archetype_vert absente : conservé en session.")


def main() -> None:
    st.set_page_config(page_title=f"{NOM_SOLUTION} — Trajectoire & Normes", page_icon="🌿", layout="wide")
    ensure_state()
    vue = render_sidebar()
    dossier = get_active_vert()
    if vue == "Audit & Simulation":
        render_audit_vert(dossier)
    else:
        render_portefeuille_vert()


if __name__ == "__main__":
    main()
