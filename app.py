import html
import io
import os
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

try:
    from supabase import create_client
except Exception:
    create_client = None


st.set_page_config(page_title="Archétype Vert — Audit, Trajectoire & Pédagogie", layout="wide")

NOM_SOLUTION = "Archétype Vert"
SIGNATURE_SOLUTION = "Mesurer la trajectoire environnementale face à la SNBC et aux normes. Éclairer et expliquer chaque arbitrage."
MENTION_IDENTITE = (
    "Archétype Vert — Audit environnemental rétrospectif, à date & prospectif "
    "(Collectivités, Entreprises & ESS) • Calibrage sectoriel, SNBC (-4,2 %/an) & Pédagogie comité."
)
SEUIL_POSITIF = 65.0
RYTHME_SNBC_ANNUEL_PCT = 4.2

SOURCES_OBJECTIF = [
    "Plan de transition / feuille de route interne",
    "Rapport RSE / VSME / CSRD / Budget Vert",
    "Décision de direction / délibération de comité",
    "Aucune formalisation écrite (qualifié par questionnaire)",
]

METHODES_SAISIE = [
    "1. Bilan GES existant (diagnostiqueur)",
    "2. Import des comptes (CSV / Excel / FEC)",
    "3. Estimation à partir des factures / données d'activité",
]

TAILLES_STRUCTURE: Dict[str, Dict[str, Any]] = {
    "Petite structure (TPE, asso locale, commune < 3 500 hab.)": {
        "code": "petite",
        "seuil_solde_defaut_ke": -10.0,
        "seuil_effort_facture_pct": 25.0,
        "ratio_dette_facture_max": 3.0,
        "plancher_dette_ke": 150.0,
        "explication": (
            "Trésorerie sensible : une charge nette > 10 k€/an ou des travaux thermiques dépassant 3 ans de facture "
            "énergétique pèsent vite sur l'équilibre financier. Plusieurs normes lourdes (Audit énergie, Budget Vert) ne sont pas obligatoires."
        ),
    },
    "Structure intermédiaire (PME, ETI, ville moyenne / EPCI)": {
        "code": "moyenne",
        "seuil_solde_defaut_ke": -35.0,
        "seuil_effort_facture_pct": 35.0,
        "ratio_dette_facture_max": 3.5,
        "plancher_dette_ke": 500.0,
        "explication": (
            "Capacité d'emprunt structurée mais exposée au Décret Tertiaire (>= 1 000 m²) et au Décret BACS. "
            "L'enjeu est d'équilibrer les annuités d'emprunt par les économies d'énergie et les aides (CEE, ADEME, Fonds Vert)."
        ),
    },
    "Grande structure (Grande entreprise, agglomération / métropole)": {
        "code": "grande",
        "seuil_solde_defaut_ke": -120.0,
        "seuil_effort_facture_pct": 45.0,
        "ratio_dette_facture_max": 4.0,
        "plancher_dette_ke": 1500.0,
        "explication": (
            "Assujettissement quasi complet aux obligations légales (OPERAT, Audit énergétique > 2 750 MWh/an ou ISO 50001, "
            "CSRD ou Budget Vert I4CE, BACS). L'évaluation porte fortement sur la conformité stricte et l'alignement SNBC."
        ),
    },
}

LEXIQUE_PEDAGOGIQUE: List[Tuple[str, str, str]] = [
    (
        "tCO2e (Tonne équivalent CO2)",
        "Unité universelle qui ramène tous les gaz à effet de serre (CO2, méthane, gaz fluorés…) à un même impact climatique.",
        "À dire en comité : « 1 tCO2e correspond environ à un aller-retour Paris–New York en avion ou 5 000 km en voiture thermique. »",
    ),
    (
        "SNBC & SBTi (-4,2 % / an)",
        "Stratégie Nationale Bas-Carbone (France) et Science Based Targets (Accords de Paris 1,5 °C). Exigent une baisse absolue d'environ 4,2 % par an des émissions.",
        "À dire en comité : « Plutôt que de juger l'entité sur son propre objectif, nous la mesurons face au rythme officiel de -4,2 %/an requis pour respecter les Accords de Paris. »",
    ),
    (
        "ACT® (ADEME)",
        "Méthode officielle de l'ADEME (« Assessing Low Carbon Transition ») qui évalue si le plan d'investissement d'une organisation est crédible face à ses promesses climatiques.",
        "À dire en comité : « Notre outil reprend l'esprit d'ACT® : on vérifie que les euros investis produisent réellement les baisses de CO2 annoncées. »",
    ),
    (
        "CAPEX brut, CAPEX net & OPEX",
        "CAPEX brut = coût total des travaux/achats. CAPEX net = reste à payer une fois déduites les subventions (CEE, ADEME, Fonds Vert). OPEX = dépenses ou économies annuelles de fonctionnement.",
        "À dire en comité : « Le CAPEX net est l'effort réel à financer ; l'OPEX négatif signifie que le projet fait gagner de l'argent chaque année sur les factures. »",
    ),
    (
        "Dette thermique du bâti",
        "Montant estimé des travaux de rénovation énergétique en retard sur les bâtiments (isolation, chauffage vétuste, passoires thermiques).",
        "À dire en comité : « C'est un passif caché : ne pas traiter la dette thermique expose à la hausse des prix de l'énergie et aux sanctions du Décret Tertiaire. »",
    ),
    (
        "Effet rebond (Coefficient de prudence)",
        "Phénomène courant où une partie des économies théoriques est perdue par un changement d'usage (ex. chauffer à 21 °C au lieu de 19 °C après avoir isolé).",
        "À dire en comité : « Par prudence d'audit, nous retirons 8 à 20 % des gains théoriques annoncés par les devis pour éviter toute mauvaise surprise. »",
    ),
    (
        "Décret Tertiaire (OPERAT) & BACS",
        "Décret Tertiaire : obligation de réduire l'énergie de -40 % d'ici 2030 pour les bâtiments >= 1 000 m² (déclaration annuelle sur OPERAT). BACS : obligation d'installer un pilotage automatique du chauffage/clim (GTB).",
        "À dire en comité : « Ce sont des obligations légales fermes : en cas de non-respect, le dossier ne peut pas dépasser 59/100 dans notre grille. »",
    ),
    (
        "Taxonomie UE & Principe DNSH",
        "Règle européenne (« Do No Significant Harm » = ne pas causer de préjudice important) : un projet bon pour le carbone ne doit pas dégrader l'eau, la biodiversité ou polluer ailleurs.",
        "À dire en comité : « C'est le passeport exigé aujourd'hui par les banques et fonds publics pour accorder des prêts verts ou subventions. »",
    ),
    (
        "ZAN & Loi AGEC",
        "ZAN = Zéro Artificialisation Nette des sols (construire sur l'existant plutôt que bétonner des terres). Loi AGEC = loi anti-gaspillage imposant le tri et la valorisation matière.",
        "À dire en comité : « La transition ne se limite pas au CO2 : nous mesurons aussi l'économie de matières et la préservation du foncier. »",
    ),
]

ETALONS_PAR_PROFIL: Dict[str, Dict[str, Dict[str, Any]]] = {
    "Entreprise (PME / ETI)": {
        "Industrie & Production économe (réf. type Pocheco / Kersia — ACT® ADEME)": {
            "desc": "Industrie ayant investi dans l'isolation des ateliers, la récupération de chaleur et la sobriété matière : baisse GES >= 4,2 %/an autofinancée en ~7 ans par les économies d'exploitation.",
            "scores": [90.0, 89.0, 95.0, 88.0, 92.0],
        },
        "Tertiaire, Services & Négoce bas-carbone (bureaux sobres & flotte électrique)": {
            "desc": "Entreprise de services alignée Décret Tertiaire (-40 %), flotte électrifiée + mobilité douce, achats responsables structurés (VSME) et numérique sobre.",
            "scores": [88.0, 90.0, 94.0, 84.0, 90.0],
        },
    },
    "Collectivité territoriale": {
        "Métropole / Agglomération 5 étoiles ADEME (réf. type Rennes / Lyon)": {
            "desc": "Collectivité labellisée Climat-Air-Énergie 5 étoiles (> 75 % du potentiel d'actions audité) : rénovation massive des écoles/bâtiments (-35 % énergie), Budget Vert I4CE et SPASER exemplaires.",
            "scores": [90.0, 90.0, 95.0, 86.0, 92.0],
        },
        "Commune / Intercommunalité rurale ou périurbaine sobre & résiliente": {
            "desc": "Collectivité à taille humaine ayant priorisé la rénovation de ses bâtiments communaux (chaufferie biomasse/PAC), l'éclairage public LED (-60 %) et zéro étalement urbain (réhabilitation de bourg).",
            "scores": [87.0, 89.0, 92.0, 88.0, 88.0],
        },
    },
    "Structure ESS / Association": {
        "Acteur circulaire & insertion (réf. type Réseau Envie / Ressourcerie)": {
            "desc": "Structure ESUS dont le cœur de métier évite l'extraction de matières (> 85 % de réemploi/valorisation), installée sur un site réhabilité avec logistique décarbonée.",
            "scores": [88.0, 85.0, 92.0, 95.0, 90.0],
        },
        "Coopérative / Association médico-sociale ou culturelle sobre (réf. type Enercoop / Tiers-lieu)": {
            "desc": "Structure à gouvernance partagée combinant rénovation thermique du bâti d'accueil, mutualisation des espaces et des véhicules, alimentation/achats locaux et reporting d'impact.",
            "scores": [87.0, 88.0, 92.0, 88.0, 90.0],
        },
    },
}

PROFILS_ENTITE: Dict[str, Dict[str, Any]] = {
    "Entreprise (PME / ETI)": {
        "code_naf_type": "25.11Z",
        "leviers_fin": "CEE (Certificats d'Économies d'Énergie), Aides ADEME (Tremplin, Diag Décarbon'Action), Prêts Verts Bpifrance / banques",
        "cadre_type": "Taxonomie UE / DNSH, CSRD ou standard PME volontaire (VSME), Décret tertiaire, Audit énergie (> 2 750 MWh), BACS",
    },
    "Collectivité territoriale": {
        "code_naf_type": "84.11Z",
        "leviers_fin": "Fonds Vert (État), ADEME (ACTEE / Chaleur Renouvelable), CEE, Intracting & Prêts Banque des Territoires",
        "cadre_type": "Budget Vert I4CE (>= 3 500 hab.), SPASER, Objectif ZAN, Décret tertiaire (OPERAT), Décret BACS",
    },
    "Structure ESS / Association": {
        "code_naf_type": "88.99B",
        "leviers_fin": "Fonds Vert / ADEME, CEE, Contrats à impact / France Active / Banque des Territoires, aides régionales & mécénat",
        "cadre_type": "Agrément ESUS, Objectifs de Développement Durable (ODD), Décret tertiaire (si >= 1 000 m²), sobriété & réemploi",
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
        "label": "Décret Tertiaire / OPERAT (bâtiments tertiaires >= 1 000 m²)",
        "desc": "Oblige tout propriétaire ou occupant de bâtiments tertiaires (bureaux, écoles, commerces, mairies, locaux associatifs…) d'au moins 1 000 m² cumulés à réduire sa consommation d'énergie de -40 % en 2030 et à la déclarer chaque année sur la plateforme OPERAT de l'ADEME.",
        "seuil_clair": "Obligatoire dès 1 000 m² de surfaces tertiaires (public ou privé). En dessous de 1 000 m² ou pour un atelier 100 % industriel : choisir 'Non applicable'.",
        "manquements": [
            "Déclaration annuelle sur la plateforme OPERAT non effectuée",
            "Année de référence et niveau de consommation cible non définis",
            "Absence de plan d'action chiffré vers -40 % (2030)",
        ],
        "juridique": "Mise en demeure (3 mois), amende jusqu'à 7 500 € par bâtiment et publication publique du nom de la structure.",
        "economique": "Factures d'énergie non maîtrisées, blocage de certaines aides publiques et décote immobilière (valeur verte).",
        "environnemental": "Gaspillage thermique durable et retard sur la trajectoire nationale.",
    },
    "reg_audit_sme_energie": {
        "label": "Audit énergétique obligatoire (>= 2 750 MWh/an) ou ISO 50001",
        "desc": "Depuis la réforme européenne transposée en droit français, l'obligation d'audit énergétique tous les 4 ans dépend de l'énergie consommée : dès 2 750 MWh/an (2,75 GWh) un audit est obligatoire ; dès 23 600 MWh/an un Système de Management de l'Énergie (ISO 50001) est requis.",
        "seuil_clair": "Obligatoire pour les entreprises consommant >= 2 750 MWh/an (toutes énergies confondues). En dessous de 2 750 MWh/an : choisir 'Non applicable' (audit volontaire aidé par l'ADEME).",
        "manquements": [
            "Audit énergétique réglementaire non réalisé ou expiré (> 4 ans)",
            "Périmètre couvert inférieur à 80 % de la facture énergétique",
            "Absence de plan de suivi des actions issues de l'audit",
        ],
        "juridique": "Sanction administrative pouvant atteindre 2 % du chiffre d'affaires HT (4 % en cas de récidive).",
        "economique": "Perte de 10 à 20 % d'économies rapides à faible coût de mise en œuvre.",
        "environnemental": "Surconsommations invisibles sur les machines, le froid, l'air comprimé ou le chauffage.",
    },
    "reg_decret_bacs": {
        "label": "Décret BACS (pilotage automatique chauffage / clim — GTB)",
        "desc": "Oblige les bâtiments tertiaires équipés de gros systèmes de chauffage/climatisation à installer une Gestion Technique du Bâtiment (GTB) qui coupe ou réduit automatiquement les équipements quand les locaux sont vides.",
        "seuil_clair": "Obligatoire depuis 2025 si puissance CVC > 290 kW ; échéance au 1er janvier 2030 entre 70 kW et 290 kW (sauf si temps de retour > 10 ans prouvé). Petits chauffages < 70 kW : 'Non applicable'.",
        "manquements": [
            "Système de pilotage GTB classe A/B absent sur équipements > 290 kW (ou non planifié d'ici 2030 pour > 70 kW)",
            "Absence de suivi des dérives ou de réglage des plages horaires",
            "Pas d'étude économique justifiant une dérogation (ROI > 10 ans)",
        ],
        "juridique": "Non-conformité réglementaire lors des contrôles techniques et contentieux bailleur/locataire.",
        "economique": "Surfacturation de 15 à 25 % liée au chauffage ou à la climatisation la nuit et le week-end.",
        "environnemental": "Émissions inutiles sans aucun gain de confort pour les occupants.",
    },
    "reg_taxonomie_dnsh": {
        "label": "Taxonomie européenne & principe DNSH (« Ne pas nuire »)",
        "desc": "Grille européenne utilisée par les banques, Bpifrance, la Banque des Territoires et l'État (Fonds Vert) pour vérifier qu'un investissement dit 'vert' ne cause pas de dégât collatéral sur l'eau, la biodiversité, les déchets ou la pollution.",
        "seuil_clair": "S'applique dès que la structure sollicite un prêt vert, des fonds européens, le Fonds Vert ou publie un rapport extra-financier.",
        "manquements": [
            "Aucun contrôle de l'impact du projet sur l'eau, la biodiversité ou la recyclabilité (DNSH)",
            "Absence de justificatifs techniques des fournisseurs / devis",
            "Risque d'effet négatif collatéral non anticipé",
        ],
        "juridique": "Risque de requalification pour allégation environnementale trompeuse (greenwashing / directive EmpCo).",
        "economique": "Refus ou perte de bonification sur les subventions publiques (Fonds Vert, ADEME) et prêts bancaires verts.",
        "environnemental": "Transfert de pollution d'un domaine (carbone) vers un autre (eau, sols, déchets).",
    },
    "reg_cadre_specifique": {
        "label": "Gouvernance & transparence (Budget Vert >= 3 500 hab., CSRD/VSME, ESUS)",
        "desc": "Vérifie que l'ambition écologique est inscrite dans les documents officiels de pilotage : annexe obligatoire 'Budget Vert' au compte administratif pour les collectivités >= 3 500 habitants (et SPASER pour les grands acheteurs), reporting CSRD ou VSME pour les entreprises, bilan ESUS pour l'ESS.",
        "seuil_clair": "Obligatoire pour les collectivités >= 3 500 hab. (Budget Vert), les grandes entreprises (CSRD) et les structures agréées ESUS. Volontaire (recommandé via norme PME 'VSME') pour les TPE/PME.",
        "manquements": [
            "Annexe Budget Vert (>= 3 500 hab.) ou bilan extra-financier non produit",
            "Aucun indicateur climat/énergie présenté chaque année en conseil / comité de direction",
            "Budget d'investissement voté sans analyse de son impact carbone",
        ],
        "juridique": "Illégalité formelle des documents budgétaires (collectivités >= 3 500 hab.) ou défaut de reporting légal.",
        "economique": "Pénalisation dans les appels d'offres publics et privés intégrant désormais 10 à 30 % de critères RSE/carbone.",
        "environnemental": "Décisions financières prises en aveugle vis-à-vis de la trajectoire écologique.",
    },
}


# =============================================================================
# UTILITAIRES ROBUSTES & CALIBRAGE SECTORIEL AUTOMATIQUE
# =============================================================================
def s_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None:
            return default
        f = float(val)
        return default if pd.isna(f) else f
    except Exception:
        return default


def s_int(val: Any, default: int = 1) -> int:
    try:
        if val is None:
            return default
        return int(float(val))
    except Exception:
        return default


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


def normalize_taille(taille: str) -> str:
    if taille in TAILLES_STRUCTURE:
        return taille
    if "Petite" in str(taille) or "TPE" in str(taille):
        return list(TAILLES_STRUCTURE.keys())[0]
    if "Grande" in str(taille):
        return list(TAILLES_STRUCTURE.keys())[2]
    return list(TAILLES_STRUCTURE.keys())[1]


def determiner_ponderation_sectorielle(profil: str, code_naf: str, energie_mwh: float) -> Tuple[Dict[str, float], str]:
    """Calcule la pondération des 5 axes selon le secteur (NAF), le profil et l'intensité énergétique."""
    naf_clean = str(code_naf).strip()[:2]
    # Codes NAF industriels, agricoles, BTP ou transports (01 à 43, 49 à 53)
    secteurs_intensifs = {
        "01", "02", "03", "10", "11", "13", "14", "15", "16", "17", "18", "19", "20",
        "21", "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33",
        "35", "36", "37", "38", "39", "41", "42", "43", "49", "50", "51", "52",
    }

    if profil == "Collectivité territoriale":
        poids = {"carbone": 0.25, "energie": 0.25, "normes": 0.25, "ressources": 0.15, "preuves": 0.10}
        motif = (
            "Calibrage Collectivité : équilibre renforcé entre Carbone (25 %), Patrimoine énergétique (25 %) "
            "et Conformité publique OPERAT / Budget Vert / ZAN (25 %)."
        )
    elif profil == "Structure ESS / Association":
        poids = {"carbone": 0.25, "energie": 0.20, "normes": 0.15, "ressources": 0.25, "preuves": 0.15}
        motif = (
            "Calibrage ESS / Association : valorisation accrue du modèle circulaire, réemploi & sobriété foncière (25 %) "
            "et de la gouvernance / preuves d'impact (15 %)."
        )
    elif naf_clean in secteurs_intensifs or energie_mwh >= 2000.0:
        poids = {"carbone": 0.35, "energie": 0.30, "normes": 0.15, "ressources": 0.10, "preuves": 0.10}
        motif = (
            f"Calibrage Industrie / Transport / Fort consommateur (NAF {code_naf}) : priorité donnée à la décarbonation "
            f"physique (35 %) et à l'efficacité énergétique des procédés/bâtiments (30 %)."
        )
    else:
        poids = {"carbone": 0.30, "energie": 0.20, "normes": 0.20, "ressources": 0.20, "preuves": 0.10}
        motif = (
            f"Calibrage Tertiaire / Services / Commerce (NAF {code_naf}) : poids équilibré incluant 20 % sur les achats, "
            f"déchets et sobriété immobilière et 20 % sur la conformité tertiaire."
        )
    return poids, motif


def recommander_applicabilite_normes(dossier: Dict[str, Any]) -> Dict[str, Tuple[str, str]]:
    """Renvoie (statut_conseille_si_non_applicable, explication_pedagogique) pour chaque norme selon la taille et les MWh."""
    profil = dossier["profil_entite"]
    t_code = TAILLES_STRUCTURE[normalize_taille(dossier.get("taille_structure", ""))]["code"]
    en_mwh = s_float(dossier.get("energie_t0_mwh"), 0.0)

    res: Dict[str, Tuple[str, str]] = {}

    # 1. Décret tertiaire
    if t_code == "petite" and en_mwh < 150.0:
        res["reg_decret_tertiaire"] = (
            "Non applicable",
            f"Avec {en_mwh:.0f} MWh/an et un profil Petite structure, vos locaux font probablement moins de 1 000 m² tertiaires (vérifiez la surface cumulée : si < 1 000 m², mettez 'Non applicable').",
        )
    else:
        res["reg_decret_tertiaire"] = (
            "Partiel",
            f"Structure moyenne/grande ou consommation significative ({en_mwh:.0f} MWh/an) : si vos surfaces tertiaires atteignent >= 1 000 m², la déclaration OPERAT et la cible -40 % (2030) sont obligatoires.",
        )

    # 2. Audit énergétique >= 2 750 MWh/an
    if profil != "Entreprise (PME / ETI)" and t_code == "petite":
        res["reg_audit_sme_energie"] = (
            "Non applicable",
            "Petite collectivité / association sous le seuil de 2 750 MWh/an : l'audit énergétique légal n'est pas obligatoire (reste conseillé sur base volontaire).",
        )
    elif en_mwh < 2750.0 and t_code != "grande":
        res["reg_audit_sme_energie"] = (
            "Non applicable",
            f"Consommation saisie ({en_mwh:.0f} MWh/an) inférieure au seuil légal de 2 750 MWh/an : l'audit réglementaire obligatoire ne s'impose pas.",
        )
    elif en_mwh >= 23600.0:
        res["reg_audit_sme_energie"] = (
            "Partiel",
            f"Consommation >= 23 600 MWh/an ({en_mwh:.0f} MWh/an) : certification ISO 50001 obligatoire.",
        )
    else:
        res["reg_audit_sme_energie"] = (
            "Partiel",
            f"Consommation >= 2 750 MWh/an ({en_mwh:.0f} MWh/an) ou grande entité : audit énergétique réglementaire obligatoire tous les 4 ans.",
        )

    # 3. Décret BACS
    if t_code == "petite" and en_mwh < 250.0:
        res["reg_decret_bacs"] = (
            "Non applicable",
            "Chauffage/climatisation probablement inférieur à 70 kW : non assujetti au Décret BACS.",
        )
    else:
        res["reg_decret_bacs"] = (
            "Partiel",
            "Rappel calendrier légal : GTB obligatoire dès maintenant si système CVC > 290 kW, et d'ici le 1er janvier 2030 entre 70 kW et 290 kW.",
        )

    # 4. Taxonomie / DNSH
    res["reg_taxonomie_dnsh"] = (
        "Partiel",
        "Attendu par les financeurs (banques, Bpifrance, Banque des Territoires, Fonds Vert, ADEME) dès qu'un financement fléché 'vert' est demandé.",
    )

    # 5. Cadre spécifique
    if profil == "Collectivité territoriale" and t_code == "petite":
        res["reg_cadre_specifique"] = (
            "Non applicable",
            "Commune < 3 500 habitants : l'annexe 'Budget Vert' n'est pas obligatoire par la loi (mais valorisée si démarche volontaire).",
        )
    elif profil == "Entreprise (PME / ETI)" and t_code in ("petite", "moyenne"):
        res["reg_cadre_specifique"] = (
            "Partiel",
            "Hors seuil CSRD obligatoire des très grandes entreprises, mais les banques et donneurs d'ordres demandent désormais le format simplifié PME (VSME).",
        )
    else:
        res["reg_cadre_specifique"] = (
            "Partiel",
            "Cadre obligatoire applicable selon votre statut (Budget Vert >= 3 500 hab. & SPASER, CSRD grande entreprise ou bilan ESUS).",
        )

    return res


def default_suivi_3ans(ges_t0: float, energie_t0: float) -> List[Dict[str, Any]]:
    return [
        {"Exercice": "Année N (T+1)", "actif": True, "ges_t": round(ges_t0 * 0.95, 1), "energie_mwh": round(energie_t0 * 0.95, 1), "capex_ke": 100.0},
        {"Exercice": "Année N+1 (T+2)", "actif": False, "ges_t": round(ges_t0 * 0.90, 1), "energie_mwh": round(energie_t0 * 0.90, 1), "capex_ke": 80.0},
        {"Exercice": "Année N+2 (T+3)", "actif": False, "ges_t": round(ges_t0 * 0.86, 1), "energie_mwh": round(energie_t0 * 0.86, 1), "capex_ke": 40.0},
    ]


def sanitize_dossier(raw: Dict[str, Any], idx: int = 1) -> Dict[str, Any]:
    d = dict(raw) if isinstance(raw, dict) else {}
    d["id"] = str(d.get("id", f"vert-{idx}"))
    d["nom_cible"] = str(d.get("nom_cible", d.get("nom", f"Dossier {idx}")))
    d["profil_entite"] = normalize_profil(str(d.get("profil_entite", d.get("profil", "Entreprise (PME / ETI)"))))
    d["taille_structure"] = normalize_taille(str(d.get("taille_structure", list(TAILLES_STRUCTURE.keys())[1])))

    p_info = PROFILS_ENTITE[d["profil_entite"]]
    t_info = TAILLES_STRUCTURE[d["taille_structure"]]
    etalons_dispo = list(ETALONS_PAR_PROFIL[d["profil_entite"]].keys())
    if d.get("sous_etalon") not in etalons_dispo:
        d["sous_etalon"] = etalons_dispo[0]

    d.setdefault("code_postal", "35000")
    d.setdefault("code_naf", p_info["code_naf_type"])
    d.setdefault("methode_saisie", METHODES_SAISIE[2])
    d.setdefault("source_donnees", "Estimation paramétrique (factures / données d'activité)")
    d.setdefault("source_terrain", "Saisie manuelle / estimation initiale")
    d["ges_retro_n3_t"] = s_float(d.get("ges_retro_n3_t"), 1000.0)
    d["ges_retro_n1_t"] = s_float(d.get("ges_retro_n1_t"), 950.0)
    d["taux_evol_activite_pct"] = s_float(d.get("taux_evol_activite_pct"), 0.0)
    d["est_elec_mwh"] = s_float(d.get("est_elec_mwh"), 500.0)
    d["est_gaz_mwh"] = s_float(d.get("est_gaz_mwh"), 500.0)
    d["est_carburant_l"] = s_float(d.get("est_carburant_l"), 15000.0)
    d["est_achats_ke"] = s_float(d.get("est_achats_ke"), 600.0)
    d["fe_elec_kg_mwh"] = s_float(d.get("fe_elec_kg_mwh"), 55.0)
    d["fe_gaz_kg_mwh"] = s_float(d.get("fe_gaz_kg_mwh"), 227.0)
    d["fe_carburant_kg_l"] = s_float(d.get("fe_carburant_kg_l"), 2.7)
    d["fe_achats_kg_ke"] = s_float(d.get("fe_achats_kg_ke"), 280.0)
    d["ges_brut_t0_t"] = s_float(d.get("ges_brut_t0_t"), 900.0)
    d["energie_t0_mwh"] = s_float(d.get("energie_t0_mwh"), 1800.0)
    d["prix_energie_eur_mwh"] = s_float(d.get("prix_energie_eur_mwh"), 130.0)
    d["part_verte_depenses_pct"] = s_float(d.get("part_verte_depenses_pct"), 45.0)
    d["dette_thermique_ke"] = s_float(d.get("dette_thermique_ke"), 500.0)
    d["taux_valorisation_dechets_pct"] = s_float(d.get("taux_valorisation_dechets_pct"), 60.0)
    d["sobriete_fonciere_pct"] = s_float(d.get("sobriete_fonciere_pct"), 75.0)
    d["preuves_validees"] = bool(d.get("preuves_validees", False))
    d["horizon_ans"] = max(1, min(20, s_int(d.get("horizon_ans"), 7)))
    d["part_emprunt_pct"] = s_float(d.get("part_emprunt_pct"), 70.0)
    d["duree_emprunt_ans"] = max(1, min(25, s_int(d.get("duree_emprunt_ans"), 7)))
    d["taux_emprunt_pct"] = s_float(d.get("taux_emprunt_pct"), 3.5)
    d["seuil_effort_facture_pct"] = s_float(d.get("seuil_effort_facture_pct"), float(t_info["seuil_effort_facture_pct"]))
    d["seuil_solde_annuel_ke"] = s_float(d.get("seuil_solde_annuel_ke"), float(t_info["seuil_solde_defaut_ke"]))
    if not isinstance(d.get("decisions_liste"), list):
        d["decisions_liste"] = []
    d.setdefault("source_objectif", SOURCES_OBJECTIF[0])
    d["objectif_reduction_ges_pct"] = s_float(d.get("objectif_reduction_ges_pct"), 30.0)
    d["compensation_active"] = bool(d.get("compensation_active", False))
    d["part_compensee_objectif_pct"] = s_float(d.get("part_compensee_objectif_pct"), 0.0)
    d["cout_compensation_eur_t"] = s_float(d.get("cout_compensation_eur_t"), 45.0)
    d["qualite_compensation_ok"] = bool(d.get("qualite_compensation_ok", True))
    for k_reg in NORMES:
        d.setdefault(k_reg, "Partiel")
    if not isinstance(d.get("reg_manquements"), dict):
        d["reg_manquements"] = {}

    d["suivi_actif"] = bool(d.get("suivi_actif", False))
    suivi_3 = d.get("suivi_3ans")
    defs = default_suivi_3ans(d["ges_brut_t0_t"], d["energie_t0_mwh"])
    if not isinstance(suivi_3, list) or len(suivi_3) != 3:
        d["suivi_3ans"] = defs
    else:
        clean_s = []
        for j in range(3):
            item = suivi_3[j] if isinstance(suivi_3[j], dict) else {}
            clean_s.append({
                "Exercice": defs[j]["Exercice"],
                "actif": bool(item.get("actif", j == 0)),
                "ges_t": s_float(item.get("ges_t"), defs[j]["ges_t"]),
                "energie_mwh": s_float(item.get("energie_mwh"), defs[j]["energie_mwh"]),
                "capex_ke": s_float(item.get("capex_ke"), defs[j]["capex_ke"]),
            })
        d["suivi_3ans"] = clean_s

    d.setdefault("diagnostic_editable", "")
    d.setdefault("recommandations_editables", "")
    d.setdefault("avis_editable", "")
    return d


def default_dossiers_vert() -> List[Dict[str, Any]]:
    t_keys = list(TAILLES_STRUCTURE.keys())
    raw_list = [
        {
            "id": "vert-pme-sans-bilan",
            "nom_cible": "SAS Armor Matériaux & Énergie",
            "profil_entite": "Entreprise (PME / ETI)",
            "taille_structure": t_keys[1],
            "code_postal": "22000",
            "code_naf": "25.11Z",
            "methode_saisie": METHODES_SAISIE[2],
            "source_donnees": "Estimation factures & données d'activité",
            "source_terrain": "Questionnaire terrain (déchets & foncier)",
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
            "source_objectif": "Aucune formalisation écrite (qualifié par questionnaire)",
            "objectif_reduction_ges_pct": 30.0,
            "reg_audit_sme_energie": "Non applicable",
            "reg_decret_bacs": "Non applicable",
            "reg_manquements": {
                "reg_decret_tertiaire": ["Absence de plan d'action chiffré vers -40 % (2030)"],
            },
        },
        {
            "id": "vert-etalon-pme",
            "nom_cible": "[ÉTALON 90+] PME Écolonomie (réf. type Pocheco / Kersia)",
            "profil_entite": "Entreprise (PME / ETI)",
            "taille_structure": t_keys[1],
            "code_postal": "59000",
            "code_naf": "17.23Z",
            "methode_saisie": METHODES_SAISIE[0],
            "source_donnees": "Bilan GES validé & audit énergétique",
            "source_terrain": "Registre déchets / bilans prestataires validés",
            "ges_retro_n3_t": 920.0,
            "ges_retro_n1_t": 780.0,
            "ges_brut_t0_t": 720.0,
            "energie_t0_mwh": 1600.0,
            "prix_energie_eur_mwh": 130.0,
            "part_verte_depenses_pct": 78.0,
            "dette_thermique_ke": 120.0,
            "taux_valorisation_dechets_pct": 92.0,
            "sobriete_fonciere_pct": 95.0,
            "preuves_validees": True,
            "horizon_ans": 7,
            "part_emprunt_pct": 60.0,
            "duree_emprunt_ans": 7,
            "taux_emprunt_pct": 3.0,
            "decisions_liste": [
                {
                    "nom": "Isolation toitures + récupération chaleur procédés + solaire",
                    "type_decision": "Procédés, équipements énergétiques & GTB (paramétrique MWh)",
                    "capex_brut_ke": 680.0,
                    "cofinancements_verts_ke": 210.0,
                    "opex_annuel_var_ke": -18.0,
                    "ges_evites_projet_t": 245.0,
                    "gain_energie_mwh": 640.0,
                    "effet_rebond_pct": 5.0,
                    "note": "Démarche ACT® ADEME alignée SBTi (-4,6 %/an) autofinancée à 7 ans.",
                }
            ],
            "source_objectif": "Rapport RSE / VSME / CSRD / Budget Vert",
            "objectif_reduction_ges_pct": 32.0,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Oui",
            "reg_decret_bacs": "Oui",
            "reg_taxonomie_dnsh": "Oui",
            "reg_cadre_specifique": "Oui",
        },
        {
            "id": "vert-coll-mobilite",
            "nom_cible": "Agglomération — Arbitrage Mobilité & Patrimoine",
            "profil_entite": "Collectivité territoriale",
            "taille_structure": t_keys[2],
            "code_postal": "35000",
            "code_naf": "84.11Z",
            "methode_saisie": METHODES_SAISIE[0],
            "source_donnees": "Bilan GES validé & OPERAT",
            "source_terrain": "RPQS / Budget Vert consolidé",
            "ges_retro_n3_t": 14200.0,
            "ges_retro_n1_t": 13550.0,
            "taux_evol_activite_pct": -2.0,
            "ges_brut_t0_t": 13200.0,
            "energie_t0_mwh": 26200.0,
            "prix_energie_eur_mwh": 135.0,
            "part_verte_depenses_pct": 55.0,
            "dette_thermique_ke": 2400.0,
            "taux_valorisation_dechets_pct": 64.0,
            "sobriete_fonciere_pct": 76.0,
            "preuves_validees": True,
            "horizon_ans": 10,
            "part_emprunt_pct": 80.0,
            "duree_emprunt_ans": 15,
            "taux_emprunt_pct": 3.2,
            "decisions_liste": [
                {
                    "nom": "Rénovation écoles/bâtiments publics + réseau cyclable structurant",
                    "type_decision": "Rénovation énergétique patrimoine public / écoles (paramétrique m²)",
                    "capex_brut_ke": 5600.0,
                    "cofinancements_verts_ke": 2200.0,
                    "opex_annuel_var_ke": -95.0,
                    "ges_evites_projet_t": 4200.0,
                    "gain_energie_mwh": 6800.0,
                    "effet_rebond_pct": 10.0,
                    "note": "Trajectoire inspirée des collectivités labellisées Climat-Air-Énergie.",
                }
            ],
            "source_objectif": "Plan de transition / feuille de route interne",
            "objectif_reduction_ges_pct": 40.0,
            "compensation_active": True,
            "part_compensee_objectif_pct": 10.0,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Oui",
            "reg_decret_bacs": "Partiel",
            "reg_taxonomie_dnsh": "Oui",
            "reg_cadre_specifique": "Oui",
            "reg_manquements": {
                "reg_decret_bacs": ["Absence de suivi des dérives ou de réglage des plages horaires"],
            },
        },
        {
            "id": "vert-ess-diagnostic",
            "nom_cible": "SCIC Tiers-Lieu & Réemploi Solidaire",
            "profil_entite": "Structure ESS / Association",
            "taille_structure": t_keys[0],
            "code_postal": "44000",
            "code_naf": "88.99B",
            "methode_saisie": METHODES_SAISIE[1],
            "source_donnees": "Import comptable (CSV / Excel / FEC)",
            "source_terrain": "Questionnaire terrain (déchets & foncier)",
            "ges_retro_n3_t": 480.0,
            "ges_retro_n1_t": 440.0,
            "ges_brut_t0_t": 420.0,
            "energie_t0_mwh": 840.0,
            "prix_energie_eur_mwh": 140.0,
            "part_verte_depenses_pct": 72.0,
            "dette_thermique_ke": 220.0,
            "taux_valorisation_dechets_pct": 85.0,
            "sobriete_fonciere_pct": 95.0,
            "preuves_validees": True,
            "horizon_ans": 5,
            "decisions_liste": [
                {
                    "nom": "Isolation tiers-lieu & électrification utilitaires collecte",
                    "type_decision": "Sobriété & rénovation des locaux / tiers-lieu (paramétrique m²)",
                    "capex_brut_ke": 160.0,
                    "cofinancements_verts_ke": 65.0,
                    "opex_annuel_var_ke": -5.0,
                    "ges_evites_projet_t": 95.0,
                    "gain_energie_mwh": 210.0,
                    "effet_rebond_pct": 10.0,
                    "note": "Alignement critères ESUS et référentiel type Envie / Enercoop.",
                }
            ],
            "source_objectif": "Décision de direction / délibération de comité",
            "objectif_reduction_ges_pct": 25.0,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Non applicable",
            "reg_decret_bacs": "Non applicable",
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


def calculer_annuite_emprunt(capital_ke: float, taux_pct: float, duree_ans: int) -> float:
    if capital_ke <= 0 or duree_ans <= 0:
        return 0.0
    r = max(0.0, taux_pct) / 100.0
    if r == 0.0:
        return round(capital_ke / float(duree_ans), 1)
    return round(capital_ke * (r / (1.0 - (1.0 + r) ** (-duree_ans))), 1)


def estimer_ges_activite(dossier: Dict[str, Any]) -> float:
    ges_kg = (
        max(0.0, s_float(dossier.get("est_elec_mwh"))) * max(0.0, s_float(dossier.get("fe_elec_kg_mwh"), 55.0))
        + max(0.0, s_float(dossier.get("est_gaz_mwh"))) * max(0.0, s_float(dossier.get("fe_gaz_kg_mwh"), 227.0))
        + max(0.0, s_float(dossier.get("est_carburant_l"))) * max(0.0, s_float(dossier.get("fe_carburant_kg_l"), 2.7))
        + max(0.0, s_float(dossier.get("est_achats_ke"))) * max(0.0, s_float(dossier.get("fe_achats_kg_ke"), 280.0))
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


# =============================================================================
# MOTEUR D'ÉVALUATION CALIBRÉ (TAILLE + SECTEUR NAF + SOUS-ÉTALONS)
# =============================================================================
def evaluer_dossier(dossier: Dict[str, Any]) -> Dict[str, Any]:
    profil = normalize_profil(dossier.get("profil_entite", ""))
    taille_lbl = normalize_taille(dossier.get("taille_structure", ""))
    p_info = PROFILS_ENTITE[profil]
    t_info = TAILLES_STRUCTURE[taille_lbl]

    etalons_map = ETALONS_PAR_PROFIL[profil]
    sous_etalon_nom = str(dossier.get("sous_etalon") or list(etalons_map.keys())[0])
    if sous_etalon_nom not in etalons_map:
        sous_etalon_nom = list(etalons_map.keys())[0]
    etalon_meta = etalons_map[sous_etalon_nom]
    etalon_vals = etalon_meta["scores"]

    ges_n3 = max(0.0, s_float(dossier.get("ges_retro_n3_t")))
    ges_n1 = max(0.0, s_float(dossier.get("ges_retro_n1_t")))
    var_retro_pct = round(((ges_n1 - ges_n3) / ges_n3) * 100.0, 1) if ges_n3 > 0 else 0.0

    ges_t0 = max(0.0, s_float(dossier.get("ges_brut_t0_t")))
    energie_t0 = max(0.0, s_float(dossier.get("energie_t0_mwh")))
    prix_mwh = max(0.0, s_float(dossier.get("prix_energie_eur_mwh"), 130.0))
    facture_t0_ke = round((energie_t0 * prix_mwh) / 1000.0, 1)

    horizon = max(1, s_int(dossier.get("horizon_ans"), 7))
    liste_dec = dossier.get("decisions_liste", [])

    capex_brut = sum(max(0.0, s_float(x.get("capex_brut_ke"))) for x in liste_dec)
    cofin = sum(min(max(0.0, s_float(x.get("capex_brut_ke"))), max(0.0, s_float(x.get("cofinancements_verts_ke")))) for x in liste_dec)
    capex_net = round(capex_brut - cofin, 1)

    ges_evites = round(sum(s_float(x.get("ges_evites_projet_t")) * (1.0 - min(80.0, max(0.0, s_float(x.get("effet_rebond_pct")))) / 100.0) for x in liste_dec), 1)
    gain_mwh = round(sum(s_float(x.get("gain_energie_mwh")) * (1.0 - min(80.0, max(0.0, s_float(x.get("effet_rebond_pct")))) / 100.0) for x in liste_dec), 1)
    opex_hors_en = round(sum(s_float(x.get("opex_annuel_var_ke")) for x in liste_dec), 1)
    eco_energie_ke = round((gain_mwh * prix_mwh) / 1000.0, 1)
    opex_total_var = round(opex_hors_en - eco_energie_ke, 1)

    part_emp = min(100.0, max(0.0, s_float(dossier.get("part_emprunt_pct"), 70.0)))
    duree_emp = max(1, s_int(dossier.get("duree_emprunt_ans"), 7))
    taux_emp = max(0.0, s_float(dossier.get("taux_emprunt_pct"), 3.5))
    emprunt_ke = round(capex_net * (part_emp / 100.0), 1)
    apport_ke = round(capex_net - emprunt_ke, 1)
    annuite_ke = calculer_annuite_emprunt(emprunt_ke, taux_emp, duree_emp)

    flux_exploit_annuel_ke = round(-opex_total_var, 1)
    solde_annuel_emprunt_ke = round(flux_exploit_annuel_ke - annuite_ke, 1)
    ratio_effort_facture_pct = round((annuite_ke / facture_t0_ke) * 100.0, 1) if facture_t0_ke > 0 else 0.0

    seuil_effort_pct = s_float(dossier.get("seuil_effort_facture_pct"), float(t_info["seuil_effort_facture_pct"]))
    seuil_solde_ke = s_float(dossier.get("seuil_solde_annuel_ke"), float(t_info["seuil_solde_defaut_ke"]))

    # Seuil de dette thermique proportionnel à la taille et à la facture énergétique
    seuil_dette_proportionnel_ke = round(
        max(float(t_info["plancher_dette_ke"]), facture_t0_ke * float(t_info["ratio_dette_facture_max"])),
        0,
    )

    cible_snbc_pct = round(min(90.0, RYTHME_SNBC_ANNUEL_PCT * horizon), 1)
    source_obj = str(dossier.get("source_objectif") or SOURCES_OBJECTIF[0])
    source_donnees = str(dossier.get("source_donnees") or "Estimation paramétrique")
    source_terrain = str(dossier.get("source_terrain") or "Saisie manuelle")
    obj_declare_pct = s_float(dossier.get("objectif_reduction_ges_pct"), 30.0)
    ges_cible_declare_t = round(max(0.0, ges_t0 * (1.0 - obj_declare_pct / 100.0)), 1)

    ges_apres_dec_t = round(max(0.0, ges_t0 - ges_evites), 1)
    red_reelle_pct = round((ges_evites / ges_t0) * 100.0, 1) if ges_t0 > 0 else 0.0
    rythme_reel_annuel_pct = round(red_reelle_pct / float(horizon), 2)
    gain_energie_pct = round((gain_mwh / energie_t0) * 100.0, 1) if energie_t0 > 0 else 0.0

    prix_comp = max(0.0, s_float(dossier.get("cout_compensation_eur_t"), 45.0))
    tonnes_neutralite = ges_apres_dec_t
    cout_neutralite_ke = round((tonnes_neutralite * prix_comp) / 1000.0, 1)

    comp_active = bool(dossier.get("compensation_active", False))
    part_comp_pct = s_float(dossier.get("part_compensee_objectif_pct")) if comp_active else 0.0
    tonnes_comp = round(ges_apres_dec_t * (part_comp_pct / 100.0), 1) if comp_active else 0.0
    cout_comp_ke = round((tonnes_comp * prix_comp) / 1000.0, 1)
    ges_residuel_t = round(max(0.0, ges_apres_dec_t - tonnes_comp), 1)

    suivi_actif = bool(dossier.get("suivi_actif", False))
    suivi_3ans = dossier.get("suivi_3ans")
    if not isinstance(suivi_3ans, list) or len(suivi_3ans) != 3:
        suivi_3ans = default_suivi_3ans(ges_t0, energie_t0)

    ramp_init = min(2, horizon)
    suivi_comparatif: List[Dict[str, Any]] = []
    der_ecart_ges = 0.0
    der_exercice = "Année N (T+1)"
    der_ges_constate = ges_t0
    der_ges_projete = ges_t0
    capex_realise_cum = 0.0

    for idx_s, s_row in enumerate(suivi_3ans, start=1):
        if not bool(s_row.get("actif", False)):
            continue
        ex_nom = str(s_row.get("Exercice", f"Année N+{idx_s-1}"))
        g_const = max(0.0, s_float(s_row.get("ges_t"), ges_t0))
        e_const = max(0.0, s_float(s_row.get("energie_mwh"), energie_t0))
        c_eng = max(0.0, s_float(s_row.get("capex_ke"), 0.0))
        capex_realise_cum = round(capex_realise_cum + c_eng, 1)

        frac_y = min(1.0, idx_s / float(ramp_init)) if len(liste_dec) > 0 else 0.0
        g_proj_y = round(max(0.0, ges_t0 - ges_evites * frac_y), 1)
        ecart_y = round(g_const - g_proj_y, 1)
        red_const_y = round(((ges_t0 - g_const) / ges_t0) * 100.0, 1) if ges_t0 > 0 else 0.0

        suivi_comparatif.append({
            "Exercice": ex_nom,
            "Projeté (t/an)": g_proj_y,
            "Constaté (t/an)": round(g_const, 1),
            "Écart (t/an)": f"{ecart_y:+.1f}",
            "Réduction vs T0": f"-{red_const_y:.1f} %",
            "Énergie constatée (MWh/an)": round(e_const, 1),
            "CAPEX engagé (k€)": round(c_eng, 1),
        })
        der_exercice = ex_nom
        der_ges_constate = round(g_const, 1)
        der_ges_projete = g_proj_y
        der_ecart_ges = ecart_y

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
            statut_r = "Non conforme (Plancher légal non atteint)"
            red_flags.append(f"Infraction / Non-conformité légale : {meta['label']} ({manqs_str}).")
        elif etat == "Partiel":
            nb_part += 1
            statut_r = "Partiel / En cours"
            vigilances.append(f"Conformité partielle à régulariser : {meta['label']} — {manqs_str}.")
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

    etat_tertiaire = str(dossier.get("reg_decret_tertiaire", "Partiel"))
    cible_tertiaire_prorata = min(40.0, round(3.5 * horizon, 1))
    if etat_tertiaire in ("Oui", "Partiel") and energie_t0 >= 250.0 and gain_energie_pct < (cible_tertiaire_prorata * 0.5):
        vigilances.append(
            f"Plancher Décret Tertiaire : gain énergétique projeté (-{gain_energie_pct:.1f} %) insuffisant pour sécuriser la trajectoire légale -40 % en 2030."
        )

    dette_th = s_float(dossier.get("dette_thermique_ke"))
    part_verte = s_float(dossier.get("part_verte_depenses_pct"))
    if dette_th > seuil_dette_proportionnel_ke and part_verte < 40.0:
        red_flags.append(
            f"Dette thermique critique ({dette_th:.0f} k€ > seuil calibré de {seuil_dette_proportionnel_ke:.0f} k€) sans part verte d'investissement suffisante (< 40 %)."
        )

    if obj_declare_pct + 3.0 < cible_snbc_pct:
        vigilances.append(
            f"Ambition déclarée sous-dimensionnée : l'objectif affiché (-{obj_declare_pct:.0f} %) est inférieur à l'étalon scientifique SNBC (-{cible_snbc_pct:.1f} % sur {horizon} ans)."
        )
    if red_reelle_pct + 5.0 < obj_declare_pct:
        vigilances.append(
            f"Écart d'exécution (risque de greenwashing) : les décisions financées (-{red_reelle_pct:.1f} %) ne couvrent pas l'objectif affiché (-{obj_declare_pct:.0f} %)."
        )

    if comp_active:
        if not bool(dossier.get("qualite_compensation_ok", True)):
            red_flags.append("Compensation activée sans garantie d'additionnalité / Label Bas-Carbone.")
        if part_comp_pct > 25.0 and red_reelle_pct < (cible_snbc_pct * 0.5):
            red_flags.append(
                f"Substitution abusive par la compensation ({part_comp_pct:.0f} %) alors que la réduction à la source (-{red_reelle_pct:.1f} %) est inférieure à la moitié de la cible SNBC."
            )

    if capex_net > 0 and (solde_annuel_emprunt_ke < seuil_solde_ke and ratio_effort_facture_pct > seuil_effort_pct):
        vigilances.append(
            f"Soutenabilité financière tendue (seuils {seuil_solde_ke:+.0f} k€/an & {seuil_effort_pct:.0f} %) : solde annuel {solde_annuel_emprunt_ke:+.1f} k€/an, effort / facture T0 {ratio_effort_facture_pct:.1f} %."
        )

    if suivi_actif and suivi_comparatif and der_ecart_ges > (ges_t0 * 0.05):
        vigilances.append(
            f"Décrochage de pilotage constaté ({der_exercice}) : émissions constatées {der_ges_constate:.1f} t/an contre {der_ges_projete:.1f} t/an projetées ({der_ecart_ges:+.1f} t/an)."
        )

    preuves_ok = bool(dossier.get("preuves_validees", False))

    # Calcul des 5 axes avec malus dette thermique proportionnel à la taille
    axe_carbone_t0 = max(25.0, min(85.0, 55.0 - var_retro_pct * 1.2))
    ratio_snbc = (rythme_reel_annuel_pct / RYTHME_SNBC_ANNUEL_PCT) if RYTHME_SNBC_ANNUEL_PCT > 0 else 0.0
    axe_carbone_proj = max(25.0, min(95.0, 35.0 + ratio_snbc * 51.0 - (var_retro_pct * 0.3 if var_retro_pct > 0 else -3.0)))

    ratio_dette = (dette_th / seuil_dette_proportionnel_ke) if seuil_dette_proportionnel_ke > 0 else 0.0
    malus_dette = 15.0 if ratio_dette > 1.3 else (7.0 if ratio_dette > 0.7 else 0.0)
    axe_energie_t0 = max(25.0, min(85.0, 48.0 + part_verte * 0.35 - malus_dette))
    axe_energie_proj = max(25.0, min(95.0, axe_energie_t0 + min(35.0, gain_energie_pct * 0.9)))

    axe_normes_t0 = max(15.0, 90.0 - nb_non * 25.0 - nb_part * 9.0)
    axe_normes_proj = min(95.0, axe_normes_t0 + (5.0 if len(liste_dec) > 0 and nb_non == 0 else 0.0))

    axe_ress_t0 = max(25.0, min(92.0, 0.50 * s_float(dossier.get("taux_valorisation_dechets_pct"), 50.0) + 0.40 * s_float(dossier.get("sobriete_fonciere_pct"), 60.0) + 5.0))
    bonus_ress = 7.0 if any(k in str(x.get("type_decision", "")).lower() for x in liste_dec for k in ("circulaire", "réemploi", "foncier", "achats")) else 0.0
    axe_ress_proj = min(95.0, axe_ress_t0 + bonus_ress)

    axe_preuves_t0 = 85.0 if preuves_ok else 45.0
    axe_preuves_proj = 90.0 if (preuves_ok and abs(red_reelle_pct - obj_declare_pct) <= 8.0) else (80.0 if preuves_ok else 50.0)

    # Pondération sectorielle dynamique
    poids_sect, motif_calibrage = determiner_ponderation_sectorielle(profil, str(dossier.get("code_naf", "")), energie_t0)

    score_brut = round(
        poids_sect["carbone"] * axe_carbone_proj
        + poids_sect["energie"] * axe_energie_proj
        + poids_sect["normes"] * axe_normes_proj
        + poids_sect["ressources"] * axe_ress_proj
        + poids_sect["preuves"] * axe_preuves_proj,
        1,
    )

    ret_rf = round(len(red_flags) * 9.0, 1)
    ret_vig = round(min(12.0, len(vigilances) * 2.0), 1)
    ret_prv = 0.0 if preuves_ok else 6.0
    total_ret = round(ret_rf + ret_vig + ret_prv, 1)

    score_avant_plafond = round(max(0.0, min(100.0, score_brut - total_ret)), 1)
    plafond_legal_actif = nb_non > 0
    score_pondere = min(59.0, score_avant_plafond) if plafond_legal_actif else score_avant_plafond
    ecart_seuil = round(score_pondere - SEUIL_POSITIF, 1)

    poids_resume = (
        f"{int(poids_sect['carbone']*100)}% Carbone, {int(poids_sect['energie']*100)}% Énergie, "
        f"{int(poids_sect['normes']*100)}% Normes, {int(poids_sect['ressources']*100)}% Ressources, {int(poids_sect['preuves']*100)}% Preuves"
    )
    explication_note = (
        f"Socle calibré ({poids_resume}) = {score_brut:.1f}/100 "
        f"- retenues risques ({total_ret:.1f} pt : Red Flags -{ret_rf:.1f}, Vigilances -{ret_vig:.1f}, Preuves -{ret_prv:.1f})"
        + (" -> PLAFONNÉ À 59/100 pour non-conformité réglementaire bloquante." if plafond_legal_actif else f" = {score_pondere:.1f}/100.")
    )

    conditions_liste = [
        {
            "libelle": f"Note globale normative >= {SEUIL_POSITIF:.0f}/100 (étalonnée SNBC -4,2 %/an)",
            "validee": score_pondere >= SEUIL_POSITIF,
            "detail": f"{score_pondere:.1f}/100 | Rythme réel : -{rythme_reel_annuel_pct:.2f} %/an (réf. SNBC : -{RYTHME_SNBC_ANNUEL_PCT:.1f} %/an)",
        },
        {
            "libelle": "Respect du plancher légal (0 norme obligatoire en statut 'Non' & 0 Red Flag)",
            "validee": len(red_flags) == 0 and nb_non == 0,
            "detail": "Planchers légaux respectés" if (len(red_flags) == 0 and nb_non == 0) else f"{nb_non} non-conformité(s) légale(s) / {len(red_flags)} Red Flag(s)",
        },
        {
            "libelle": "Crédibilité de la trajectoire et encadrement de la compensation",
            "validee": (not comp_active or part_comp_pct <= 25.0 or red_reelle_pct >= cible_snbc_pct * 0.5),
            "detail": f"Réduction source : -{red_reelle_pct:.1f} % vs SNBC -{cible_snbc_pct:.1f} % (affiché : -{obj_declare_pct:.0f} %)",
        },
        {
            "libelle": "Pièces justificatives environnementales & bilans validés",
            "validee": preuves_ok,
            "detail": f"Origine : {source_donnees} ({'Validé' if preuves_ok else 'À auditer'})",
        },
    ]

    if all(c["validee"] for c in conditions_liste) and len(vigilances) <= 1:
        statut = "Positif"
    elif score_pondere >= SEUIL_POSITIF and len(red_flags) == 0 and nb_non == 0 and preuves_ok:
        statut = "Positif sous condition"
    elif score_pondere >= 45.0:
        statut = "Vigilance / À renforcer"
    else:
        statut = "Défavorable / Non conforme"

    rows_traj = []
    ges_n2 = round((ges_n3 + ges_n1) / 2.0, 1)
    for per, val in [("N-3", ges_n3), ("N-2", ges_n2), ("N-1", ges_n1), ("T0", ges_t0)]:
        rows_traj.append({
            "Période": per,
            "Tendanciel (tCO2e)": round(val, 1),
            "Avec décisions (tCO2e)": round(val, 1),
            "Référentiel SNBC -4,2%/an (tCO2e)": round(ges_t0, 1),
            "Objectif déclaré (tCO2e)": round(ges_t0, 1),
            "Résiduel final (tCO2e)": round(val, 1),
            "Apport + Emprunt (k€)": 0.0,
            "Économies / Coûts (k€)": 0.0,
            "Trésorerie cumulée (k€)": 0.0,
        })

    solde_cum = 0.0
    annee_equilibre: Optional[str] = None
    for y in range(1, horizon + 1):
        per_lbl = f"T+{y}"
        frac = min(1.0, y / float(ramp_init)) if len(liste_dec) > 0 else 0.0
        g_dec = round(max(0.0, ges_t0 - ges_evites * frac), 1)
        c_y = round(g_dec * (part_comp_pct / 100.0), 1) if comp_active else 0.0
        g_res = round(max(0.0, g_dec - c_y), 1)
        g_snbc = round(max(0.0, ges_t0 * (1.0 - (RYTHME_SNBC_ANNUEL_PCT * y) / 100.0)), 1)
        g_obj = round(ges_t0 - (ges_t0 - ges_cible_declare_t) * (y / float(horizon)), 1)

        sortie_inv = round((apport_ke if y == 1 else 0.0) + (annuite_ke if y <= duree_emp else 0.0), 1)
        cout_c_y = round((c_y * prix_comp) / 1000.0, 1) if comp_active else 0.0
        flux_exp = round(-opex_total_var * frac - cout_c_y, 1)
        solde_cum = round(solde_cum - sortie_inv + flux_exp, 1)

        if annee_equilibre is None and capex_net > 0 and solde_cum >= 0.0:
            annee_equilibre = per_lbl

        rows_traj.append({
            "Période": per_lbl,
            "Tendanciel (tCO2e)": round(ges_t0, 1),
            "Avec décisions (tCO2e)": g_dec,
            "Référentiel SNBC -4,2%/an (tCO2e)": g_snbc,
            "Objectif déclaré (tCO2e)": g_obj,
            "Résiduel final (tCO2e)": g_res,
            "Apport + Emprunt (k€)": sortie_inv,
            "Économies / Coûts (k€)": flux_exp,
            "Trésorerie cumulée (k€)": solde_cum,
        })

    df_traj = pd.DataFrame(rows_traj)

    axes_5 = [
        {
            "Axe": f"1. Carbone & Trajectoire (poids {int(poids_sect['carbone']*100)} %)",
            "Critere": f"Rythme annuel face à la SNBC (-{RYTHME_SNBC_ANNUEL_PCT}%/an)",
            "T0 (/100)": round(axe_carbone_t0, 1),
            "Projeté (/100)": round(axe_carbone_proj, 1),
            "Évolution": f"{axe_carbone_proj - axe_carbone_t0:+.1f} pt",
            "Étalon 90+ (/100)": etalon_vals[0],
        },
        {
            "Axe": f"2. Énergie & Bâti (poids {int(poids_sect['energie']*100)} %)",
            "Critere": f"Décret Tertiaire (-40 %), part verte & dette thermique (seuil {seuil_dette_proportionnel_ke:.0f} k€)",
            "T0 (/100)": round(axe_energie_t0, 1),
            "Projeté (/100)": round(axe_energie_proj, 1),
            "Évolution": f"{axe_energie_proj - axe_energie_t0:+.1f} pt",
            "Étalon 90+ (/100)": etalon_vals[1],
        },
        {
            "Axe": f"3. Conformité légale (poids {int(poids_sect['normes']*100)} %)",
            "Critere": "Respect strict OPERAT, Audit énergie, BACS, DNSH & Budget Vert/VSME",
            "T0 (/100)": round(axe_normes_t0, 1),
            "Projeté (/100)": round(axe_normes_proj, 1),
            "Évolution": f"{axe_normes_proj - axe_normes_t0:+.1f} pt",
            "Étalon 90+ (/100)": etalon_vals[2],
        },
        {
            "Axe": f"4. Ressources & Foncier (poids {int(poids_sect['ressources']*100)} %)",
            "Critere": "Valorisation matière (Loi AGEC >= 70 %) & sobriété foncière (ZAN)",
            "T0 (/100)": round(axe_ress_t0, 1),
            "Projeté (/100)": round(axe_ress_proj, 1),
            "Évolution": f"{axe_ress_proj - axe_ress_t0:+.1f} pt",
            "Étalon 90+ (/100)": etalon_vals[3],
        },
        {
            "Axe": f"5. Preuves & Crédibilité (poids {int(poids_sect['preuves']*100)} %)",
            "Critere": "Bilans audités & cohérence entre objectif affiché et actions financées",
            "T0 (/100)": round(axe_preuves_t0, 1),
            "Projeté (/100)": round(axe_preuves_proj, 1),
            "Évolution": f"{axe_preuves_proj - axe_preuves_t0:+.1f} pt",
            "Étalon 90+ (/100)": etalon_vals[4],
        },
    ]

    comp_txt = (
        f"Compensation active ({part_comp_pct:.0f} % -> {tonnes_comp:.1f} t/an, coût {cout_comp_ke:.1f} k€/an, résiduel final {ges_residuel_t:.1f} t/an)."
        if comp_active
        else f"Aucune compensation activée (reste pour neutralité carbone : {tonnes_neutralite:.1f} t/an, soit ~{cout_neutralite_ke:.1f} k€/an)."
    )
    suivi_txt = (
        f"Suivi multi-exercices actif ({len(suivi_comparatif)} exercice(s) ; dernier {der_exercice} : {der_ges_constate:.1f} t/an vs projeté {der_ges_projete:.1f} t/an, écart {der_ecart_ges:+.1f} t/an, CAPEX engagé {capex_realise_cum:.0f} k€)."
        if (suivi_actif and suivi_comparatif)
        else "Suivi N / N+1 / N+2 non activé (audit ex-ante)."
    )

    diag_defaut = (
        f"- Profil & Calibrage : {profil} | {taille_lbl} (NAF {dossier.get('code_naf', '')} • CP {dossier.get('code_postal', '')}). {motif_calibrage}\n"
        f"- Traçabilité des sources : flux/GES = {source_donnees} ; terrain = {source_terrain} ; objectif affiché = {source_obj} (-{obj_declare_pct:.0f} %) ; preuves validées = {'Oui' if preuves_ok else 'Non'}.\n"
        f"- État initial (T0) : {ges_t0:.0f} tCO2e/an (historique {var_retro_pct:+.1f} %), énergie {energie_t0:.0f} MWh/an (~{facture_t0_ke:.0f} k€/an), dette thermique {dette_th:.0f} k€ (seuil critique calibré : {seuil_dette_proportionnel_ke:.0f} k€).\n"
        f"- Positionnement SNBC ({horizon} ans) : réduction réelle projetée -{red_reelle_pct:.1f} % (-{rythme_reel_annuel_pct:.2f} %/an) vs SNBC -{cible_snbc_pct:.1f} % (-4,2 %/an).\n"
        f"- Soutenabilité financière : CAPEX net {capex_net:.0f} k€ (apport {apport_ke:.0f} k€, emprunt {emprunt_ke:.0f} k€ soit {annuite_ke:.1f} k€/an sur {duree_emp} ans ; effort / facture T0 : {ratio_effort_facture_pct:.1f} %), économie d'exploitation {flux_exploit_annuel_ke:+.1f} k€/an, solde annuel phase emprunt {solde_annuel_emprunt_ke:+.1f} k€/an, trésorerie cumulée T+{horizon} : {solde_cum:+.1f} k€.\n"
        f"- Neutralité & Suivi : {comp_txt} | {suivi_txt}"
    )

    recos_defaut = (
        f"- [Plancher réglementaire] Régulariser en priorité les obligations applicables au gabarit '{taille_lbl}' : {p_info['cadre_type']}.\n"
        f"- [Alignement SNBC & Étalon] Tendre vers le référentiel '{sous_etalon_nom}' en réduisant à la source avant toute compensation.\n"
        f"- [Soutenance & aides publiques] Mobiliser {p_info['leviers_fin']} pour alléger l'annuité d'emprunt."
    )

    diag_ret = str(dossier.get("diagnostic_editable") or "").strip() or diag_defaut
    recos_ret = str(dossier.get("recommandations_editables") or "").strip() or recos_defaut
    rf_txt = " ; ".join(red_flags) if red_flags else "Aucun Red Flag bloquant."
    vig_txt = " ; ".join(vigilances) if vigilances else "Aucune vigilance majeure."

    avis_defaut = (
        f"{NOM_SOLUTION} — AVIS EXPERT ENVIRONNEMENTAL (EN AMONT DU COMITÉ)\n"
        f"Dossier : {dossier['nom_cible']} — {profil} | {taille_lbl} (NAF {dossier['code_naf']})\n"
        f"Orientation d'avis expert : « {statut} » — Note normative calibrée : {score_pondere:.1f}/100 ({ecart_seuil:+.1f} pt vs seuil 65/100).\n"
        f"Étalon de référence : {sous_etalon_nom}.\n"
        f"Traçabilité : Données = {source_donnees} | Terrain = {source_terrain} | Objectif = {source_obj} (-{obj_declare_pct:.0f} %).\n"
        f"Règle d'évaluation : {explication_note}\n\n"
        f"1. Diagnostic, calibrage financier & suivi :\n{diag_ret}\n\n"
        f"2. Red Flags (planchers légaux / risques bloquants) : {rf_txt}\n"
        f"3. Points de vigilance & crédibilité : {vig_txt}\n\n"
        f"4. Recommandations & leviers financiers :\n{recos_ret}\n\n"
        f"{MENTION_IDENTITE}"
    )
    avis_ret = str(dossier.get("avis_editable") or "").strip() or avis_defaut

    # Éléments de langage synthétiques prêts à lire à l'oral en comité
    pitch_oral = (
        f"1) POINT DE DÉPART : « {dossier['nom_cible']} » émet aujourd'hui {ges_t0:.0f} tonnes de CO2/an pour une facture d'énergie d'environ {facture_t0_ke:.0f} k€/an ({source_donnees}).\n"
        f"2) AMBITION VS RÉALITÉ : La direction affiche un objectif de -{obj_declare_pct:.0f} % ({source_obj}). Les {len(liste_dec)} décision(s) chiffrées dans le dossier permettent concrètement d'éviter {ges_evites:.1f} tCO2e/an, soit -{red_reelle_pct:.1f} % (-{rythme_reel_annuel_pct:.2f} %/an face au repère scientifique SNBC de -4,2 %/an).\n"
        f"3) ÉQUATION FINANCIÈRE : Une fois les aides déduites, l'investissement net est de {capex_net:.0f} k€ (annuité d'emprunt de {annuite_ke:.1f} k€/an face à {flux_exploit_annuel_ke:+.1f} k€/an d'économies d'exploitation, soit un solde net de {solde_annuel_emprunt_ke:+.1f} k€/an pendant le remboursement).\n"
        f"4) VERDICT PROPOSÉ AU COMITÉ : Note normative calibrée de {score_pondere:.1f}/100 -> Avis « {statut} » ({len(red_flags)} Red Flag bloquant, {len(vigilances)} point(s) de vigilance)."
    )

    return {
        "taille_lbl": taille_lbl,
        "sous_etalon_nom": sous_etalon_nom,
        "sous_etalon_desc": etalon_meta["desc"],
        "motif_calibrage": motif_calibrage,
        "poids_resume": poids_resume,
        "seuil_dette_proportionnel_ke": seuil_dette_proportionnel_ke,
        "ges_t0": ges_t0,
        "facture_t0_ke": facture_t0_ke,
        "ges_evites": ges_evites,
        "red_reelle_pct": red_reelle_pct,
        "rythme_reel_annuel_pct": rythme_reel_annuel_pct,
        "cible_snbc_pct": cible_snbc_pct,
        "source_donnees": source_donnees,
        "source_terrain": source_terrain,
        "source_obj": source_obj,
        "obj_declare_pct": obj_declare_pct,
        "tonnes_neutralite": tonnes_neutralite,
        "cout_neutralite_ke": cout_neutralite_ke,
        "capex_net": capex_net,
        "emprunt_ke": emprunt_ke,
        "apport_ke": apport_ke,
        "annuite_ke": annuite_ke,
        "duree_emp": duree_emp,
        "flux_exploit_annuel_ke": flux_exploit_annuel_ke,
        "solde_annuel_emprunt_ke": solde_annuel_emprunt_ke,
        "ratio_effort_facture_pct": ratio_effort_facture_pct,
        "seuil_effort_pct": seuil_effort_pct,
        "seuil_solde_ke": seuil_solde_ke,
        "annee_equilibre": annee_equilibre or "Non atteint sur l'horizon",
        "opex_total_var": opex_total_var,
        "solde_fin": solde_cum,
        "comp_active": comp_active,
        "suivi_actif": suivi_actif,
        "suivi_comparatif": suivi_comparatif,
        "der_exercice": der_exercice,
        "der_ges_constate": der_ges_constate,
        "der_ges_projete": der_ges_projete,
        "der_ecart_ges": der_ecart_ges,
        "capex_realise_cum": capex_realise_cum,
        "plafond_legal_actif": plafond_legal_actif,
        "score_brut": score_brut,
        "ret_rf": ret_rf,
        "ret_vig": ret_vig,
        "ret_prv": ret_prv,
        "score_pondere": score_pondere,
        "ecart_seuil": ecart_seuil,
        "statut": statut,
        "explication_note": explication_note,
        "pitch_oral": pitch_oral,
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
        "Taille / Gabarit": b["taille_lbl"],
        "Code NAF": dossier["code_naf"],
        "Code Postal": dossier["code_postal"],
        "Étalon choisi": b["sous_etalon_nom"],
        "Pondération sectorielle": b["poids_resume"],
        "Source données": b["source_donnees"],
        "Source terrain": b["source_terrain"],
        "Source objectif": b["source_obj"],
        "Note normative (/100)": b["score_pondere"],
        "Avis expert": b["statut"],
        "GES T0 (t/an)": b["ges_t0"],
        "GES évités nets (t/an)": b["ges_evites"],
        "Réduction réelle (%)": b["red_reelle_pct"],
        "Cible SNBC (%)": b["cible_snbc_pct"],
        "Objectif déclaré (%)": b["obj_declare_pct"],
        "CAPEX net (k€)": b["capex_net"],
        "Annuité emprunt (k€/an)": b["annuite_ke"],
        "Solde annuel phase emprunt (k€/an)": b["solde_annuel_emprunt_ke"],
        "Trésorerie cumulée fin horizon (k€)": b["solde_fin"],
    }])
    df_dec = pd.DataFrame(dossier["decisions_liste"]) if dossier["decisions_liste"] else pd.DataFrame([{"Décision": "Aucune décision"}])
    df_lex = pd.DataFrame([{"Terme": t, "Définition simple": d_txt, "Comment l'expliquer en comité": c_txt} for t, d_txt, c_txt in LEXIQUE_PEDAGOGIQUE])
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_synth.to_excel(writer, sheet_name="Synthese", index=False)
        b["df_traj"].to_excel(writer, sheet_name="Trajectoire_Annuelle", index=False)
        df_dec.to_excel(writer, sheet_name="Decisions", index=False)
        pd.DataFrame(b["controles_reg"]).to_excel(writer, sheet_name="Risques_Reglementaires", index=False)
        pd.DataFrame(b["axes_5"]).to_excel(writer, sheet_name="5_Axes_Etalon", index=False)
        df_lex.to_excel(writer, sheet_name="Lexique_Comite", index=False)
        if b["suivi_actif"] and b["suivi_comparatif"]:
            pd.DataFrame(b["suivi_comparatif"]).to_excel(writer, sheet_name="Suivi_Realise_Projete", index=False)
    buf.seek(0)
    return buf.getvalue()


def build_tbi_ru_html(dossier: Dict[str, Any], b: Dict[str, Any]) -> str:
    nom = html.escape(dossier["nom_cible"])
    profil = html.escape(dossier["profil_entite"])
    taille_h = html.escape(b["taille_lbl"])

    rows_axes = "".join(
        f"<tr><td><strong>{html.escape(ax['Axe'])}</strong><br><span style='color:#64748b;font-size:9.5px;'>{html.escape(ax['Critere'])}</span></td>"
        f"<td>{ax['T0 (/100)']:.1f}</td><td><strong>{ax['Projeté (/100)']:.1f}</strong> ({html.escape(ax['Évolution'])})</td>"
        f"<td>{ax['Étalon 90+ (/100)']:.0f}</td></tr>"
        for ax in b["axes_5"]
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
    pitch_html = html.escape(b["pitch_oral"]).replace("\n", "<br>")

    suivi_block = ""
    if b["suivi_actif"] and b["suivi_comparatif"]:
        rows_s = "".join(
            f"<tr><td><strong>{html.escape(sr['Exercice'])}</strong></td><td>{sr['Projeté (t/an)']:.1f}</td>"
            f"<td>{sr['Constaté (t/an)']:.1f}</td><td>{html.escape(sr['Écart (t/an)'])}</td>"
            f"<td>{sr['CAPEX engagé (k€)']:.0f}</td></tr>"
            for sr in b["suivi_comparatif"]
        )
        suivi_block = (
            f"<div class='box' style='background:#fff;'><h2>Suivi multi-exercices (Réalisé vs Projeté)</h2>"
            f"<table><thead><tr><th>Exercice</th><th>Projeté (t/an)</th><th>Constaté (t/an)</th><th>Écart</th><th>CAPEX (k€)</th></tr></thead>"
            f"<tbody>{rows_s}</tbody></table></div>"
        )

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>TBI-RU — {nom}</title>
<style>
  @page {{ size: A4; margin: 12mm; }}
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; margin: 0; padding: 18px; font-size: 11px; line-height: 1.4; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: center; background: #1e3a8a; color: #fff; padding: 14px 18px; border-radius: 8px; margin-bottom: 12px; }}
  .box {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 12px; background: #f8fafc; margin-bottom: 10px; }}
  h2 {{ margin: 0 0 6px 0; font-size: 12px; color: #1e3a8a; text-transform: uppercase; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 10px; background: #fff; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px; text-align: left; vertical-align: top; }}
  th {{ background: #e2e8f0; }}
</style></head><body>
  <div class="hdr">
    <div>
      <div style="font-size:10px;color:#bfdbfe;text-transform:uppercase;">{html.escape(NOM_SOLUTION)} • RAPPORT TBI-RU (CALIBRAGE SECTORIEL &amp; SNBC)</div>
      <div style="font-size:18px;font-weight:800;margin:3px 0;">{nom}</div>
      <div style="color:#dbeafe;">{profil} • {taille_h} • Réduction réelle : -{b['red_reelle_pct']:.1f}% vs SNBC -{b['cible_snbc_pct']:.1f}% • CAPEX net : {b['capex_net']:.0f} k€</div>
    </div>
    <div style="text-align:right;">
      <div style="font-size:22px;font-weight:800;">{b['score_pondere']:.1f} / 100</div>
      <div>Écart seuil 65 : {b['ecart_seuil']:+.1f} pt</div>
      <div style="font-weight:700;">Avis : {html.escape(b['statut'])}</div>
    </div>
  </div>
  <div class="box" style="background:#eff6ff;border-color:#93c5fd;">
    <h2>Synthèse orale prête pour le comité (4 points clés)</h2>
    <div>{pitch_html}</div>
  </div>
  <div class="box"><strong>Calibrage &amp; Traçabilité :</strong> {html.escape(b['motif_calibrage'])}<br>
  Sources : Flux/GES = {html.escape(b['source_donnees'])} | Terrain = {html.escape(b['source_terrain'])} | Objectif = {html.escape(b['source_obj'])} (-{b['obj_declare_pct']:.0f}%).<br>
  <strong>Calcul de la note :</strong> {html.escape(b['explication_note'])}<br>
  <em>Étalon 90+ comparé : {html.escape(b['sous_etalon_nom'])}</em></div>
  {suivi_block}
  <div class="box" style="background:#fff;">
    <h2>Scores sur les 5 axes pondérés (T0 vs Projeté vs Étalon 90+)</h2>
    <table><thead><tr><th>Axe &amp; Critère</th><th>T0 (/100)</th><th>Projeté (/100)</th><th>Étalon 90+</th></tr></thead><tbody>{rows_axes}</tbody></table>
  </div>
  <div class="box"><h2>4 Conditions cumulatives de validation</h2><ul>{conds_html}</ul></div>
  <div class="box" style="background:#fff;">
    <h2>Planchers légaux &amp; risques réglementaires</h2>
    <table><thead><tr><th>Exigence</th><th>Statut</th><th>Manquements</th><th>Risque juridique</th></tr></thead><tbody>{rows_reg}</tbody></table>
  </div>
  <div class="box" style="background:#fff;"><h2>Avis expert rédigé</h2><div>{avis_html}</div></div>
  <div style="font-size:9.5px;color:#64748b;margin-top:10px;">{html.escape(MENTION_IDENTITE)} — Généré le {date.today().isoformat()} • Repères clés : SNBC = -4,2%/an | Seuil positif = 65/100 | Plafond non-conformité = 59/100.</div>
</body></html>"""


# =============================================================================
# INITIALISATION & BARRE LATÉRALE AVEC LEXIQUE EXPRESS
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

vue_active = st.sidebar.radio(
    "Navigation",
    options=["Audit & Simulation", "Portefeuille multi-profils", "Guide & Lexique (Spécial Présentation)"],
)

with st.sidebar.expander("Créer un nouveau dossier"):
    with st.form("form_new_dossier"):
        new_nom = st.text_input("Nom de la structure", placeholder="Ex. Commune de Val-d'Ille")
        new_prof = st.selectbox("Profil d'entité", options=list(PROFILS_ENTITE.keys()))
        new_taille = st.selectbox("Gabarit / Taille", options=list(TAILLES_STRUCTURE.keys()), index=1)
        new_cp = st.text_input("Code postal", value="35000")
        new_naf = st.text_input("Code NAF (secteur)", value=PROFILS_ENTITE[new_prof]["code_naf_type"])
        if st.form_submit_button("Créer le dossier") and new_nom.strip():
            nid = f"vert-{len(dossiers_all)+1}-{int(datetime.utcnow().timestamp())}"
            st.session_state.dossiers_vert.append(sanitize_dossier({
                "id": nid,
                "nom_cible": new_nom.strip(),
                "profil_entite": new_prof,
                "taille_structure": new_taille,
                "code_postal": new_cp.strip() or "35000",
                "code_naf": new_naf.strip() or PROFILS_ENTITE[new_prof]["code_naf_type"],
            }, len(dossiers_all) + 1))
            st.session_state.active_vert_id = nid
            st.rerun()

with st.sidebar.expander("Antisèche sigles (SNBC, BACS, DNSH…)"):
    st.markdown(
        "- **SNBC (-4,2 %/an)** : rythme officiel de baisse CO2 pour respecter les Accords de Paris.\n"
        "- **OPERAT (Décret Tertiaire)** : -40 % d'énergie d'ici 2030 pour les bâtiments >= 1 000 m².\n"
        "- **Audit énergie** : obligatoire dès **2 750 MWh/an** consommés.\n"
        "- **BACS (GTB)** : thermostat/pilotage auto obligatoire (> 290 kW déjà actif ; > 70 kW en 2030).\n"
        "- **DNSH** : vérifier qu'un projet bas-carbone ne pollue pas l'eau ou la biodiversité.\n"
        "- **CAPEX net** : coût travaux moins les aides (CEE, ADEME, Fonds Vert).\n"
        "- **Effet rebond** : marge de sécurité retirée aux gains théoriques."
    )

st.sidebar.markdown("---")
st.sidebar.caption(MENTION_IDENTITE)


# =============================================================================
# VUE 3 : GUIDE PÉDAGOGIQUE COMPLET POUR PRÉPARER UNE PRÉSENTATION
# =============================================================================
if vue_active == "Guide & Lexique (Spécial Présentation)":
    st.title("Guide pédagogique & Antisèche de présentation en comité")
    st.info(
        "Cette page vous donne toutes les clés pour présenter un dossier Archétype Vert avec aisance face à des élus, "
        "des dirigeants ou des banquiers, même sans être ingénieur carbone."
    )

    st.subheader("1. Comment résumer la philosophie de l'outil en 30 secondes ?")
    st.markdown(
        "> *« La plupart des bilans écologiques restent déclaratifs : une structure annonce -30 %, mais personne ne vérifie si les travaux votés suffisent ni si la trésorerie peut suivre. "
        "Archétype Vert fait trois contrôles simples : **1)** il vérifie le respect des lois obligatoires (plafond à 59/100 en cas d'infraction), "
        "**2)** il mesure les projets réels face au rythme climatique officiel de **-4,2 % par an (SNBC)**, et **3)** il compare les annuités d'emprunt aux économies de factures d'énergie. »*"
    )

    st.subheader("2. Comment fonctionne le calibrage intelligent (Taille & Métier) ?")
    c_g1, c_g2 = st.columns(2)
    with c_g1:
        st.markdown("**Adaptation automatique à la taille (3 gabarits)**")
        for k_t, v_t in TAILLES_STRUCTURE.items():
            st.markdown(f"- **{k_t}** : {v_t['explication']}")
    with c_g2:
        st.markdown("**Adaptation des poids selon le métier (Code NAF & Profil)**")
        st.markdown(
            "- **Industrie / Transport / Gros consommateur** : priorité sur Carbone (35 %) + Énergie (30 %).\n"
            "- **Tertiaire / Services / Commerce** : équilibre Carbone (30 %), Énergie (20 %), Normes (20 %), Achats/Ressources (20 %).\n"
            "- **Collectivité territoriale** : poids renforcé sur Patrimoine/Énergie (25 %) et Conformité publique/Budget Vert (25 %).\n"
            "- **Structure ESS / Association** : valorisation du Réemploi/Sobriété (25 %) et des Preuves d'impact (15 %)."
        )

    st.subheader("3. Dictionnaire clair de tous les termes techniques")
    for terme, defin, oral in LEXIQUE_PEDAGOGIQUE:
        st.markdown(f"**{terme}**  \n{defin}  \n*{oral}*")
        st.markdown("---")


# =============================================================================
# VUE 2 : PORTEFEUILLE MULTI-PROFILS
# =============================================================================
elif vue_active == "Portefeuille multi-profils":
    st.title(f"{NOM_SOLUTION} — Portefeuille comparatif")
    st.caption("Vue d'ensemble des dossiers évalués avec leur gabarit, leur origine de données et leur note normative sur 100.")
    rows_pf = []
    for i, item in enumerate(st.session_state.dossiers_vert):
        ds = sanitize_dossier(item, i + 1)
        ev = evaluer_dossier(ds)
        rows_pf.append({
            "Dossier": ds["nom_cible"],
            "Profil": ds["profil_entite"],
            "Gabarit": ev["taille_lbl"].split(" (")[0],
            "GES T0 (t/an)": ev["ges_t0"],
            "Réduction réelle (%)": f"-{ev['red_reelle_pct']:.1f} %",
            "Cible SNBC (%)": f"-{ev['cible_snbc_pct']:.1f} %",
            "CAPEX net (k€)": ev["capex_net"],
            "Red Flags": len(ev["red_flags"]),
            "Note normative (/100)": ev["score_pondere"],
            "Avis expert": ev["statut"],
        })
    st.dataframe(pd.DataFrame(rows_pf), use_container_width=True)


# =============================================================================
# VUE 1 : AUDIT & SIMULATION (4 ONGLETS PÉDAGOGIQUES & CALIBRÉS)
# =============================================================================
else:
    idx_d = next((i for i, x in enumerate(st.session_state.dossiers_vert) if x["id"] == st.session_state.active_vert_id), 0)
    d = sanitize_dossier(st.session_state.dossiers_vert[idx_d], idx_d + 1)
    st.session_state.dossiers_vert[idx_d] = d
    bilan_top = evaluer_dossier(d)

    top_l, top_r1, top_r2 = st.columns([2.2, 0.9, 0.9])
    with top_l:
        st.title(f"{d['nom_cible']}")
        st.caption(
            f"**{d['profil_entite']}** • **{bilan_top['taille_lbl'].split(' (')[0]}** • NAF : **{d['code_naf']}** • "
            f"Origine : **{bilan_top['source_donnees']}** ({'Preuves validées' if d['preuves_validees'] else 'À auditer'})"
        )
    with top_r1:
        st.metric("Note normative calibrée", f"{bilan_top['score_pondere']:.1f} / 100", f"{bilan_top['ecart_seuil']:+.1f} pt vs seuil 65")
    with top_r2:
        st.metric("Avis expert (amont comité)", bilan_top["statut"])

    st.markdown("---")

    t1, t2, t3, t4 = st.tabs([
        "1. Profil, Taille & Données (T0)",
        "2. Plan d'Actions & Ambition",
        "3. Lois & Seuils Réglementaires",
        "4. Résultats, Soutenabilité & Pitch Comité",
    ])

    # -------------------------------------------------------------------------
    # ONGLET 1 : IDENTITÉ, TAILLE, MÉTIER & DONNÉES DE DÉPART
    # -------------------------------------------------------------------------
    with t1:
        with st.expander("Comprendre cet onglet (à quoi servent ces données en présentation ?)", expanded=False):
            st.markdown(
                "- **Le Profil, la Taille et le Code NAF (métier)** permettent à l'outil d'ajuster automatiquement ses exigences : on n'exige pas les mêmes obligations ni la même réserve de trésorerie d'une petite association que d'une usine ou d'une agglomération.\n"
                "- **Les 3 façons d'entrer les chiffres** vous évitent d'être bloqué : si le client a un vrai **Bilan Carbone (1)**, saisissez-le ; s'il n'a que sa **comptabilité FEC/Excel (2)**, importez-la ; s'il n'a que ses **factures d'électricité, gaz ou carburant (3)**, l'outil convertit tout seul les MWh et les litres en tonnes de CO2.\n"
                "- **La case 'Preuves / bilans validés'** indique au comité si les chiffres viennent de documents vérifiés (cochée) ou d'une première estimation déclarative (décochée, avec une retenue de prudence de -6 points)."
            )

        id1, id2, id3 = st.columns([1.2, 1.4, 0.9])
        profils_keys = list(PROFILS_ENTITE.keys())
        new_p = id1.selectbox("Profil d'entité", profils_keys, index=profils_keys.index(d["profil_entite"]), key=f"t1_prof_{d['id']}")
        if new_p != d["profil_entite"]:
            d["profil_entite"] = new_p
            d["sous_etalon"] = list(ETALONS_PAR_PROFIL[new_p].keys())[0]
            st.rerun()

        tailles_keys = list(TAILLES_STRUCTURE.keys())
        new_t = id2.selectbox("Gabarit / Taille de la structure", tailles_keys, index=tailles_keys.index(d["taille_structure"]), key=f"t1_tail_{d['id']}")
        if new_t != d["taille_structure"]:
            d["taille_structure"] = new_t
            d["seuil_solde_annuel_ke"] = float(TAILLES_STRUCTURE[new_t]["seuil_solde_defaut_ke"])
            d["seuil_effort_facture_pct"] = float(TAILLES_STRUCTURE[new_t]["seuil_effort_facture_pct"])
            st.rerun()

        d["preuves_validees"] = id3.checkbox("Preuves / bilans officiels vérifiés", value=bool(d["preuves_validees"]), key=f"t1_prv_{d['id']}")

        id4, id5, id6 = st.columns([0.8, 0.8, 1.9])
        d["code_naf"] = id4.text_input("Code NAF (secteur d'activité)", value=str(d["code_naf"]), key=f"t1_naf_{d['id']}")
        d["code_postal"] = id5.text_input("Code postal", value=str(d["code_postal"]), key=f"t1_cp_{d['id']}")
        etalons_profil = list(ETALONS_PAR_PROFIL[d["profil_entite"]].keys())
        cur_et = d.get("sous_etalon", etalons_profil[0])
        d["sous_etalon"] = id6.selectbox(
            "Acteur Étalon (90+/100) servant de point de comparaison :",
            etalons_profil,
            index=etalons_profil.index(cur_et) if cur_et in etalons_profil else 0,
            key=f"t1_set_{d['id']}",
        )

        st.info(f"**Effet du calibrage choisi :** {TAILLES_STRUCTURE[d['taille_structure']]['explication']}")

        cur_m = d.get("methode_saisie", METHODES_SAISIE[2])
        d["methode_saisie"] = st.radio(
            "Comment souhaitez-vous alimenter les chiffres de départ ?",
            METHODES_SAISIE,
            index=METHODES_SAISIE.index(cur_m) if cur_m in METHODES_SAISIE else 2,
            horizontal=True,
            key=f"t1_meth_{d['id']}",
        )
        if d["methode_saisie"] == METHODES_SAISIE[0] and "Estimation" in str(d.get("source_donnees", "")):
            d["source_donnees"] = "Bilan GES diagnostiqueur"

        if d["methode_saisie"] == METHODES_SAISIE[1]:
            st.markdown("#### Import de la balance comptable ou du FEC (.csv / .xlsx)")
            st.caption("Principe : l'outil repère les comptes d'achats d'énergie (6061), matières (601/602), transports (624/625) et travaux (21x) et applique des ratios carbone monétaires (ADEME) pour estimer l'empreinte.")
            up_file = st.file_uploader("Sélectionner un fichier comptable", type=["csv", "xlsx", "xls"], key=f"t1_up_{d['id']}")
            d["taux_evol_activite_pct"] = st.slider("Évolution annuelle moyenne de l'activité sur les 3 dernières années (%)", -15.0, 20.0, float(d["taux_evol_activite_pct"]), 1.0, key=f"t1_evc_{d['id']}")
            if up_file is not None:
                df_res, total_ges_fec, err_msg = analyser_fichier_comptable(up_file)
                if err_msg:
                    st.error(err_msg)
                elif df_res is not None:
                    st.dataframe(df_res, use_container_width=True)
                    st.success(f"Estimation comptable obtenue : {total_ges_fec:.1f} tCO2e / an.")
                    if st.button("Injecter ce résultat dans les 3 horizons", key=f"t1_bfec_{d['id']}"):
                        d["ges_brut_t0_t"] = total_ges_fec
                        d["source_donnees"] = f"Import comptable ({up_file.name})"
                        ev = d["taux_evol_activite_pct"]
                        f_n1 = 1.0 / (1.0 + ev / 100.0) if (1.0 + ev / 100.0) > 0.2 else 1.0
                        d["ges_retro_n1_t"] = round(total_ges_fec * f_n1, 1)
                        d["ges_retro_n3_t"] = round(total_ges_fec * (f_n1 ** 3), 1)
                        d["preuves_validees"] = False
                        st.rerun()

        elif d["methode_saisie"] == METHODES_SAISIE[2]:
            st.markdown("#### Estimation rapide à partir des factures annuelles")
            st.caption("Valeurs par défaut des facteurs d'émission France : Électricité ~55 kgCO2e/MWh (mix français bas-carbone), Gaz naturel ~227 kgCO2e/MWh (4x plus émetteur), Carburant routier ~2,7 kgCO2e/litre.")
            e1, e2, e3, e4 = st.columns(4)
            with e1:
                d["est_elec_mwh"] = st.number_input("Électricité (MWh/an)", min_value=0.0, value=float(d["est_elec_mwh"]), step=25.0, key=f"t1_el_{d['id']}")
                d["fe_elec_kg_mwh"] = st.number_input("Facteur élec (kgCO2e/MWh)", min_value=0.0, value=float(d["fe_elec_kg_mwh"]), step=5.0, key=f"t1_fel_{d['id']}")
            with e2:
                d["est_gaz_mwh"] = st.number_input("Gaz / fioul / chaleur (MWh/an)", min_value=0.0, value=float(d["est_gaz_mwh"]), step=25.0, key=f"t1_gz_{d['id']}")
                d["fe_gaz_kg_mwh"] = st.number_input("Facteur gaz (kgCO2e/MWh)", min_value=0.0, value=float(d["fe_gaz_kg_mwh"]), step=5.0, key=f"t1_fgz_{d['id']}")
            with e3:
                d["est_carburant_l"] = st.number_input("Carburants flotte (litres/an)", min_value=0.0, value=float(d["est_carburant_l"]), step=500.0, key=f"t1_cb_{d['id']}")
                d["fe_carburant_kg_l"] = st.number_input("Facteur carburant (kgCO2e/L)", min_value=0.0, value=float(d["fe_carburant_kg_l"]), step=0.1, key=f"t1_fcb_{d['id']}")
            with e4:
                d["est_achats_ke"] = st.number_input("Achats biens & services (k€/an)", min_value=0.0, value=float(d["est_achats_ke"]), step=50.0, key=f"t1_ac_{d['id']}")
                d["fe_achats_kg_ke"] = st.number_input("Facteur achats (kgCO2e/k€)", min_value=0.0, value=float(d["fe_achats_kg_ke"]), step=20.0, key=f"t1_fac_{d['id']}")

            d["taux_evol_activite_pct"] = st.slider("Évolution annuelle moyenne sur 3 ans (%) — sert à reconstituer le passé N-3 et N-1", -15.0, 20.0, float(d["taux_evol_activite_pct"]), 1.0, key=f"t1_evf_{d['id']}")
            ges_est = estimer_ges_activite(d)
            en_est = round(float(d["est_elec_mwh"]) + float(d["est_gaz_mwh"]), 1)
            st.write(f"**Résultat converti :** **{ges_est:.1f} tCO2e/an** et **{en_est:.0f} MWh/an** d'énergie sur bâtiment/procédés.")
            if st.button("Injecter ces factures dans les 3 horizons", key=f"t1_bfac_{d['id']}"):
                d["ges_brut_t0_t"] = ges_est
                d["source_donnees"] = "Estimation factures & données d'activité"
                if en_est > 0:
                    d["energie_t0_mwh"] = en_est
                ev = d["taux_evol_activite_pct"]
                f_n1 = 1.0 / (1.0 + ev / 100.0) if (1.0 + ev / 100.0) > 0.2 else 1.0
                d["ges_retro_n1_t"] = round(ges_est * f_n1, 1)
                d["ges_retro_n3_t"] = round(ges_est * (f_n1 ** 3), 1)
                st.rerun()

        st.markdown("---")
        st.markdown("#### Les 3 horizons temporels consolidés")
        b_seuil_info = evaluer_dossier(d)
        h1, h2, h3 = st.columns(3)
        with h1:
            st.markdown("**1. Passé récent (Rétrospectif N-3 -> N-1)**")
            st.caption("Permet de voir si la structure réduisait déjà ses émissions ou si elles dérapaient.")
            d["ges_retro_n3_t"] = st.number_input("GES il y a 3 ans — N-3 (tCO2e/an)", min_value=0.0, value=float(d["ges_retro_n3_t"]), step=20.0, key=f"t1_n3_{d['id']}")
            d["ges_retro_n1_t"] = st.number_input("GES l'an dernier — N-1 (tCO2e/an)", min_value=0.0, value=float(d["ges_retro_n1_t"]), step=20.0, key=f"t1_n1_{d['id']}")
        with h2:
            st.markdown("**2. Photographie actuelle (T0)**")
            st.caption(f"Seuil d'alerte dette thermique calibré pour votre taille : **{b_seuil_info['seuil_dette_proportionnel_ke']:.0f} k€**.")
            d["ges_brut_t0_t"] = st.number_input("Émissions actuelles T0 (tCO2e/an)", min_value=0.0, value=float(d["ges_brut_t0_t"]), step=20.0, key=f"t1_t0_{d['id']}")
            d["energie_t0_mwh"] = st.number_input("Énergie consommée T0 (MWh/an)", min_value=0.0, value=float(d["energie_t0_mwh"]), step=50.0, key=f"t1_et0_{d['id']}")
            d["prix_energie_eur_mwh"] = st.number_input("Prix moyen payé (€/MWh)", min_value=0.0, value=float(d["prix_energie_eur_mwh"]), step=5.0, key=f"t1_pm_{d['id']}")
            d["dette_thermique_ke"] = st.number_input("Dette thermique bâti — travaux en retard (k€)", min_value=0.0, value=float(d["dette_thermique_ke"]), step=50.0, key=f"t1_dt_{d['id']}")
        with h3:
            st.markdown("**3. Horizon futur & Pratiques terrain**")
            st.caption("Horizon conseillé : 5 à 7 ans (PME/ESS) ou 7 à 10 ans (Collectivités / Bâti lourd).")
            d["horizon_ans"] = st.number_input("Horizon de projection (années)", 1, 20, int(d["horizon_ans"]), 1, key=f"t1_hor_{d['id']}")
            d["part_verte_depenses_pct"] = st.slider("Part des investissements favorable à la transition (%)", 0.0, 100.0, float(d["part_verte_depenses_pct"]), 1.0, key=f"t1_pverte_{d['id']}")
            d["taux_valorisation_dechets_pct"] = st.slider("Taux de valorisation / recyclage des déchets (%)", 0.0, 100.0, float(d["taux_valorisation_dechets_pct"]), 1.0, key=f"t1_vd_{d['id']}")
            d["sobriete_fonciere_pct"] = st.slider("Indice de sobriété foncière — ZAN (%)", 0.0, 100.0, float(d["sobriete_fonciere_pct"]), 1.0, key=f"t1_sf_{d['id']}")

        with st.expander("Pas de chiffres précis sur les déchets ou le foncier ? Utilisez le Questionnaire terrain (toutes structures)"):
            st.caption("Répondez à ces 4 questions concrètes : l'outil traduit vos pratiques réelles en pourcentages cohérents.")
            qt1, qt2 = st.columns(2)
            with qt1:
                qd_tri = st.selectbox(
                    "1. Tri, réemploi & valorisation des déchets courants :",
                    [
                        "Collecte mixte majoritaire / peu de tri structuré",
                        "Tri de base (papier/carton/emballages) ponctuel",
                        "Filières de tri, recyclage ou réemploi organisées sur les flux principaux",
                        "Valorisation matière/énergétique poussée et filières circulaires structurées",
                    ],
                    index=2,
                    key=f"t1_qd1_{d['id']}",
                )
                qd_spec = st.selectbox(
                    "2. Suivi des déchets spécifiques / dangereux / biodéchets :",
                    [
                        "Aucun suivi distinct des flux spécifiques",
                        "Bordereaux / prestataires ponctuels sans consolidation",
                        "Suivi régulier avec prestataires identifiés (ex. BSD / biodéchets)",
                        "Traçabilité complète et réduction à la source documentée",
                    ],
                    index=2,
                    key=f"t1_qd2_{d['id']}",
                )
            with qt2:
                qf_bati = st.selectbox(
                    "3. Politique immobilière & foncière (usage des terrains et bâtiments) :",
                    [
                        "Extensions neuves sur terres non bâties avec faible optimisation",
                        "Arbitrage mixte selon opportunités / contraintes d'activité",
                        "Priorité donnée aux locaux existants, à la mutualisation ou réhabilitation",
                        "Sobriété foncière exemplaire (zéro artificialisation / réhabilitation de friches)",
                    ],
                    index=2,
                    key=f"t1_qf1_{d['id']}",
                )
                qf_trac = st.selectbox(
                    "4. Niveau de preuves disponibles sur ces deux sujets :",
                    [
                        "Estimation orale / observation terrain sans document",
                        "Quelques factures ou attestations prestataires éparses",
                        "Tableaux de suivi annuels ou registres prestataires consolidés",
                    ],
                    index=1,
                    key=f"t1_qf2_{d['id']}",
                )

            scores_tri = [25.0, 48.0, 72.0, 90.0]
            scores_spec = [25.0, 45.0, 70.0, 88.0]
            idx_tri = ["Collecte mixte", "Tri de base", "Filières de tri", "Valorisation matière"]
            i_t = next((i for i, k in enumerate(idx_tri) if k in qd_tri), 2)
            idx_sp = ["Aucun suivi", "Bordereaux", "Suivi régulier", "Traçabilité complète"]
            i_s = next((i for i, k in enumerate(idx_sp) if k in qd_spec), 2)
            valo_est = float(round(0.60 * scores_tri[i_t] + 0.40 * scores_spec[i_s], 0))

            scores_fonc = [30.0, 55.0, 78.0, 93.0]
            idx_fn = ["Extensions", "Arbitrage mixte", "Priorité donnée", "Sobriété foncière"]
            i_f = next((i for i, k in enumerate(idx_fn) if k in qf_bati), 2)
            sob_est = float(scores_fonc[i_f])

            st.write(f"**Estimation traduite :** Valorisation déchets = **{valo_est:.0f} %** (Loi AGEC vise >= 70 %) | Sobriété foncière = **{sob_est:.0f} %**.")
            if st.button("Appliquer ces pourcentages terrain au dossier", key=f"t1_bqterr_{d['id']}"):
                d["taux_valorisation_dechets_pct"] = valo_est
                d["sobriete_fonciere_pct"] = sob_est
                d["source_terrain"] = f"Questionnaire terrain ({qf_trac.split(' (')[0]})"
                if "Tableaux de suivi" not in qf_trac:
                    d["preuves_validees"] = False
                st.rerun()

    # -------------------------------------------------------------------------
    # ONGLET 2 : DÉCISIONS CONCRÈTES, AMBITION & COMPENSATION
    # -------------------------------------------------------------------------
    with t2:
        ev_live = evaluer_dossier(d)
        with st.expander("Comprendre cet onglet (la différence entre 'promesse' et 'plan d'actions')", expanded=False):
            st.markdown(
                "- **C'est ici que se joue la crédibilité du dossier :** dans beaucoup de présentations, la direction annonce un objectif (ex. *-30 %*), mais sans chiffrer les projets qui permettent d'y arriver.\n"
                "- **En haut**, le calculateur vous aide à chiffrer des décisions concrètes (isoler tant de m², remplacer tant de véhicules, passer en LED…) même si vous n'avez pas encore tous les devis.\n"
                "- **En bas**, vous saisissez l'objectif affiché par la direction (ou vous l'estimez via le questionnaire). L'outil vérifiera automatiquement si les décisions financées couvrent bien la promesse.\n"
                "- **Règle d'or sur la compensation carbone :** acheter des crédits carbone ne remplace jamais la baisse réelle des émissions. Si une structure compense beaucoup sans réduire à la source, l'outil déclenche un *Red Flag*."
            )

        st.subheader("Bilan en direct de votre plan d'actions")
        n1, n2, n3, n4 = st.columns(4)
        n1.metric("Émissions actuelles (T0)", f"{ev_live['ges_t0']:.0f} t/an")
        n2.metric("Baisse réelle par vos actions", f"-{ev_live['ges_evites']:.1f} t/an", f"-{ev_live['red_reelle_pct']:.1f}% (Cible SNBC : -{ev_live['cible_snbc_pct']:.1f}%)")
        n3.metric("Émissions restantes après actions", f"{ev_live['tonnes_neutralite']:.1f} t/an")
        n4.metric("Coût si compensation de 100 % du reste", f"{ev_live['cout_neutralite_ke']:.1f} k€/an", f"à {float(d['cout_compensation_eur_t']):.0f} €/t")

        st.markdown("---")
        st.subheader(f"Simuler et ajouter une décision concrète ({d['profil_entite']})")
        familles = DECISIONS_PAR_PROFIL.get(d["profil_entite"], DECISIONS_PAR_PROFIL["Entreprise (PME / ETI)"])
        sel_fam = st.selectbox("Choisir un type d'action :", options=familles, key=f"t2_fam_{d['id']}")

        p_nom, p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond, p_note = "", 0.0, 0.0, 0.0, 0.0, 0.0, 10.0, ""

        if "paramétrique m²" in sel_fam:
            pc1, pc2 = st.columns(2)
            surf = pc1.number_input("Surface de bâtiment à rénover / isoler (m²)", min_value=10.0, value=1000.0, step=100.0, key=f"t2_surf_{d['id']}")
            chauf = pc2.selectbox("Énergie de chauffage actuelle", ["Gaz naturel", "Fioul", "Électricité"], key=f"t2_chauf_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({surf:.0f} m², {chauf})"
            p_capex = round(surf * 0.22, 1)
            p_cofin = round(p_capex * 0.30, 1)
            p_mwh = round(surf * 0.09, 1)
            fe_ch = 227.0 if chauf == "Gaz naturel" else (324.0 if chauf == "Fioul" else 55.0)
            p_ges = round((p_mwh * fe_ch) / 1000.0, 1)
            p_opex = -2.0
            p_rebond = 10.0
            p_note = f"Ordres de grandeur ADEME/CEE sur {surf:.0f} m² chauffés au {chauf.lower()}."

        elif "paramétrique flotte" in sel_fam:
            pc1, pc2 = st.columns(2)
            nb_veh = pc1.number_input("Nombre de véhicules thermiques remplacés / évités", min_value=1, value=5, step=1, key=f"t2_nbveh_{d['id']}")
            km_an = pc2.number_input("Distance moyenne parcourue par véhicule (km/an)", min_value=1000, value=20000, step=2000, key=f"t2_kman_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({nb_veh} véh., {km_an} km/an)"
            p_capex = round(nb_veh * 38.0, 1)
            p_cofin = round(nb_veh * 5.0, 1)
            p_ges = round((nb_veh * km_an * 0.15) / 1000.0, 1)
            p_opex = round(-nb_veh * 1.5, 1)
            p_rebond = 15.0
            p_note = f"Passage bas-carbone sur {nb_veh} véhicules (économie carburant & entretien incluse)."

        elif "paramétrique salariés" in sel_fam:
            pc1, pc2, pc3 = st.columns(3)
            nb_sal = pc1.number_input("Nombre de personnes concernées", min_value=1, value=25, step=5, key=f"t2_sal_{d['id']}")
            j_tt = pc2.slider("Jours télétravaillés / mutualisés par semaine", 1, 5, 2, key=f"t2_jtt_{d['id']}")
            dist_ar = pc3.number_input("Trajet moyen aller-retour évité (km)", min_value=2.0, value=30.0, step=5.0, key=f"t2_dist_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({nb_sal} pers., {j_tt}j/sem)"
            p_capex = round(nb_sal * 0.6, 1)
            p_ges = round((nb_sal * j_tt * 45 * dist_ar * 0.18) / 1000.0, 1)
            p_opex = round(-nb_sal * 0.2, 1)
            p_mwh = round(nb_sal * j_tt * 0.3, 1)
            p_rebond = 20.0
            p_note = "Prudence effet rebond réglée à 20 % (chauffage domicile & déplacements annexes)."

        elif "paramétrique MWh" in sel_fam:
            pc1, pc2 = st.columns(2)
            conso_c = pc1.number_input("Consommation actuelle de l'équipement ciblé (MWh/an)", min_value=10.0, value=800.0, step=50.0, key=f"t2_mwh_{d['id']}")
            gain_p = pc2.slider("Pourcentage d'économie d'énergie visé (%)", 5, 60, 25, key=f"t2_gp_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} (-{gain_p}% sur {conso_c:.0f} MWh)"
            p_mwh = round(conso_c * (gain_p / 100.0), 1)
            p_capex = round(p_mwh * 1.1, 1)
            p_cofin = round(p_capex * 0.25, 1)
            p_ges = round((p_mwh * 160.0) / 1000.0, 1)
            p_opex = 2.0
            p_rebond = 8.0
            p_note = " Modernisation LED, récupération de chaleur, variateurs ou pilotage GTB."

        elif "paramétrique achats" in sel_fam:
            pc1, pc2 = st.columns(2)
            ach_k = pc1.number_input("Montant annuel d'achats ciblé (k€/an)", min_value=10.0, value=500.0, step=50.0, key=f"t2_ack_{d['id']}")
            red_a = pc2.slider("Baisse d'impact carbone visée sur ces achats (%)", 5, 60, 25, key=f"t2_ra_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} (-{red_a}% sur {ach_k:.0f} k€)"
            p_capex = round(ach_k * 0.08, 1)
            p_cofin = round(p_capex * 0.25, 1)
            p_ges = round((ach_k * 350.0 * (red_a / 100.0)) / 1000.0, 1)
            p_opex = round(ach_k * 0.01, 1)
            p_rebond = 10.0
            p_note = "intégration de matières recyclées, réemploi, éco-conception ou circuits courts."

        elif "forfait ajustable" in sel_fam:
            p_nom = sel_fam.split(" (")[0]
            p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond = 1500.0, 600.0, 20.0, 350.0, 300.0, 15.0
            p_note = "Base forfaitaire collectivité à ajuster avec les chiffrages des services techniques."

        with st.form(f"t2_form_dec_{d['id']}"):
            st.caption("Vérifiez ou corrigez librement les montants proposés ci-dessous (si vous avez un devis réel, remplacez directement les chiffres) :")
            f_nom = st.text_input("Nom de l'action", value=p_nom, placeholder="Ex. Remplacement chaudière gaz par PAC")
            c1, c2, c3 = st.columns(3)
            f_capex = c1.number_input("Coût total travaux — CAPEX brut (k€)", min_value=0.0, value=float(p_capex), step=10.0)
            f_cofin = c1.number_input("Subventions attendues — CEE / ADEME / Fonds Vert (k€)", min_value=0.0, value=float(p_cofin), step=10.0)
            f_opex = c2.number_input("Coût ou gain annuel hors énergie (k€/an, mettre '-' si économie)", value=float(p_opex), step=2.0)
            f_rebond = c2.slider("Marge de prudence / effet rebond (%)", 0.0, 60.0, float(p_rebond), 5.0)
            f_ges = c3.number_input("CO2 évité brut avant prudence (tCO2e/an)", min_value=0.0, value=float(p_ges), step=5.0)
            f_mwh = c3.number_input("Énergie économisée brute (MWh/an)", min_value=0.0, value=float(p_mwh), step=10.0)
            f_note = st.text_input("Explication / source du chiffrage (pour le rapport)", value=p_note)
            if st.form_submit_button("Ajouter cette action au dossier"):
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
            st.markdown("#### Actions retenues dans le plan de transition")
            st.dataframe(pd.DataFrame(d["decisions_liste"]), use_container_width=True)
            bd1, bd2 = st.columns([1, 3])
            if bd1.button("Retirer la dernière action", key=f"t2_del1_{d['id']}"):
                d["decisions_liste"].pop()
                st.rerun()
            if bd2.button("Effacer toutes les actions", key=f"t2_delall_{d['id']}"):
                d["decisions_liste"] = []
                st.rerun()

        st.markdown("---")
        st.markdown("#### Ambition affichée par la direction & Politique de compensation")
        cur_src = str(d.get("source_objectif") or SOURCES_OBJECTIF[0])
        d["source_objectif"] = st.selectbox(
            "Où la direction a-t-elle annoncé son objectif écologique ?",
            options=SOURCES_OBJECTIF,
            index=SOURCES_OBJECTIF.index(cur_src) if cur_src in SOURCES_OBJECTIF else 0,
            key=f"t2_src_{d['id']}",
        )

        with st.expander("Questionnaire d'ambition (utile pour toute structure n'ayant pas de plan climat ou rapport RSE écrit)", expanded=(d["source_objectif"] == SOURCES_OBJECTIF[-1])):
            q1 = st.radio(
                "1. Quel est le discours actuel des dirigeants / élus sur la baisse des émissions ?",
                [
                    "Simple intention de faire attention aux consommations sans chiffre précis",
                    "Volonté de réduire les factures d'énergie et de carburant à budget maîtrisé",
                    "Volonté affirmée de s'aligner sur les objectifs climatiques nationaux (SNBC)",
                ],
                index=1,
                key=f"t2_q1_{d['id']}",
            )
            q2 = st.multiselect(
                "2. Quels domaines la direction est-elle prête à transformer ?",
                ["Énergie / chauffage / éclairage", "Flotte / déplacements", "Achats / matières / déchets", "Foncier / bâti"],
                default=["Énergie / chauffage / éclairage", "Flotte / déplacements"],
                key=f"t2_q2_{d['id']}",
            )
            q3 = st.selectbox(
                "3. Comment ces sujets sont-ils suivis en réunion de direction / conseil ?",
                ["Pas de suivi régulier", "Regard annuel sur les factures d'énergie", "Tableau de bord suivi régulièrement en comité"],
                index=1,
                key=f"t2_q3_{d['id']}",
            )
            q4 = st.selectbox(
                "4. Position vis-à-vis de l'achat de crédits carbone (compensation) :",
                ["Aucune compensation prévue", "Uniquement en complément après avoir réduit nos émissions", "Compter fortement sur la compensation dès maintenant"],
                index=0,
                key=f"t2_q4_{d['id']}",
            )

            base_q = 12.0 if "Simple intention" in q1 else (24.0 if "factures" in q1 else min(42.0, round(RYTHME_SNBC_ANNUEL_PCT * float(d["horizon_ans"]), 0)))
            bonus_perim = min(8.0, float(len(q2)) * 2.0)
            bonus_suivi = 0.0 if "Pas de suivi" in q3 else (3.0 if "annuel" in q3 else 6.0)
            obj_estime_q = float(min(85.0, round(base_q + bonus_perim + bonus_suivi, 0)))

            st.write(f"**Ambition équivalente traduite :** **-{obj_estime_q:.0f} %** sur {d['horizon_ans']} ans.")
            if st.button("Utiliser cette estimation comme objectif affiché", key=f"t2_bq_{d['id']}"):
                d["objectif_reduction_ges_pct"] = obj_estime_q
                d["source_objectif"] = "Aucune formalisation écrite (qualifié par questionnaire)"
                if "complément" in q4:
                    d["compensation_active"] = True
                    d["part_compensee_objectif_pct"] = 10.0
                    d["qualite_compensation_ok"] = True
                elif "fortement" in q4:
                    d["compensation_active"] = True
                    d["part_compensee_objectif_pct"] = 40.0
                    d["qualite_compensation_ok"] = False
                d["preuves_validees"] = False
                st.rerun()

        o1, o2 = st.columns(2)
        with o1:
            d["objectif_reduction_ges_pct"] = st.slider("Objectif de baisse GES affiché par la direction (%)", 0.0, 90.0, float(d["objectif_reduction_ges_pct"]), 1.0, key=f"t2_obj_{d['id']}")
            d["cout_compensation_eur_t"] = st.number_input("Coût unitaire d'un crédit carbone certifié (€/tCO2e, réf. Label Bas-Carbone ~35-55 €)", min_value=0.0, value=float(d["cout_compensation_eur_t"]), step=5.0, key=f"t2_pco_{d['id']}")
            d["compensation_active"] = st.checkbox("Inclure un budget annuel de compensation carbone", value=bool(d["compensation_active"]), key=f"t2_ca_{d['id']}")
        with o2:
            if d["compensation_active"]:
                d["part_compensee_objectif_pct"] = st.slider("Pourcentage des émissions restantes que l'on compense (%)", 0.0, 100.0, float(d["part_compensee_objectif_pct"]), 1.0, key=f"t2_pcp_{d['id']}")
                d["qualite_compensation_ok"] = st.checkbox("Projets certifiés (Label Bas-Carbone / additionnalité vérifiée)", value=bool(d["qualite_compensation_ok"]), key=f"t2_qco_{d['id']}")
                if st.button("Simuler la contribution neutralité complète (100 % du résiduel)", key=f"t2_bneut_{d['id']}"):
                    d["part_compensee_objectif_pct"] = 100.0
                    st.rerun()

    # -------------------------------------------------------------------------
    # ONGLET 3 : NORMES AVEC ASSISTANT DE SEUILS SELON LA TAILLE ET LES MWH
    # -------------------------------------------------------------------------
    with t3:
        st.subheader("Vérification des lois obligatoires & aide aux seuils d'assujettissement")
        st.info(
            "**Comment expliquer cet onglet en présentation :** *« Une structure ne peut pas être notée positivement si elle est en infraction avec la loi. "
            "Mais toutes les lois ne s'appliquent pas à tout le monde : ci-dessous, l'outil nous indique automatiquement quelles lois concernent réellement la taille et la consommation du dossier. "
            "Si une obligation réelle est à 'Non', la note finale est plafonnée à 59/100. »*"
        )

        recos_app = recommander_applicabilite_normes(d)
        if st.button("Pré-régler automatiquement les statuts 'Non applicable' selon la taille et les MWh du dossier", key=f"t3_auto_{d['id']}"):
            for k_r, (stat_sugg, _) in recos_app.items():
                if stat_sugg == "Non applicable":
                    d[k_r] = "Non applicable"
                    d["reg_manquements"][k_r] = []
            st.rerun()

        choix_r = ["Oui", "Partiel", "Non", "Non applicable"]

        for k_reg, meta in NORMES.items():
            st.markdown("---")
            rc1, rc2 = st.columns([2.3, 0.9])
            stat_conseil, motif_app = recos_app[k_reg]
            with rc1:
                st.markdown(f"**{meta['label']}**")
                st.write(meta["desc"])
                st.caption(f"Règle de seuil : {meta['seuil_clair']}")
                st.info(f"**Diagnostic d'applicabilité pour ce dossier :** {motif_app}")
            with rc2:
                cur_v = str(d.get(k_reg, "Partiel"))
                d[k_reg] = st.selectbox(
                    "Statut retenu",
                    choix_r,
                    index=choix_r.index(cur_v) if cur_v in choix_r else 1,
                    key=f"t3_sr_{k_reg}_{d['id']}",
                )

            if d[k_reg] in ("Partiel", "Non"):
                prev_m = d["reg_manquements"].get(k_reg, [])
                d["reg_manquements"][k_reg] = st.multiselect(
                    "Cochez précisément ce qu'il reste à mettre en conformité :",
                    options=meta["manquements"],
                    default=[m for m in prev_m if m in meta["manquements"]],
                    key=f"t3_mq_{k_reg}_{d['id']}",
                )
                rk1, rk2, rk3 = st.columns(3)
                rk1.error(f"**Risque juridique :** {meta['juridique']}")
                rk2.warning(f"**Risque financier :** {meta['economique']}")
                rk3.info(f"**Impact écologique :** {meta['environnemental']}")
            else:
                d["reg_manquements"][k_reg] = []

        st.markdown("---")
        st.markdown("#### Tableau récapitulatif de conformité")
        st.dataframe(pd.DataFrame(evaluer_dossier(d)["controles_reg"]), use_container_width=True)

    # -------------------------------------------------------------------------
    # ONGLET 4 : RÉSULTATS, SOUTENABILITÉ, SUIVI & PITCH DE PRÉSENTATION
    # -------------------------------------------------------------------------
    with t4:
        st.subheader("1. Financement du plan d'actions & Soutenabilité budgétaire")
        st.caption("Renseignez comment le reste à charge (CAPEX net, après déduction des subventions) est financé entre autofinancement et emprunt bancaire :")
        f1, f2, f3 = st.columns(3)
        d["part_emprunt_pct"] = f1.slider("Part financée par emprunt bancaire (%)", 0.0, 100.0, float(d["part_emprunt_pct"]), 5.0, key=f"t4_fe_{d['id']}")
        d["duree_emprunt_ans"] = f2.number_input("Durée du prêt (années)", 1, 25, int(d["duree_emprunt_ans"]), 1, key=f"t4_fd_{d['id']}")
        d["taux_emprunt_pct"] = f3.number_input("Taux d'intérêt annuel du prêt (%)", 0.0, 12.0, float(d["taux_emprunt_pct"]), 0.25, key=f"t4_ft_{d['id']}")

        with st.expander("Ajuster manuellement les seuils de tolérance financière (pré-calibrés selon la taille)"):
            t_def = TAILLES_STRUCTURE[d["taille_structure"]]
            sc1, sc2, sc3 = st.columns([1.2, 1.2, 0.8])
            d["seuil_solde_annuel_ke"] = sc1.number_input(
                "Perte nette annuelle maximale tolérée pendant l'emprunt (k€/an)",
                min_value=-1000.0,
                max_value=200.0,
                value=float(d.get("seuil_solde_annuel_ke", t_def["seuil_solde_defaut_ke"])),
                step=5.0,
                key=f"t4_ssolde_{d['id']}",
            )
            d["seuil_effort_facture_pct"] = sc2.slider(
                "Ratio max Annuité d'emprunt / Facture d'énergie actuelle (%)",
                5.0,
                120.0,
                float(d.get("seuil_effort_facture_pct", t_def["seuil_effort_facture_pct"])),
                5.0,
                key=f"t4_seff_{d['id']}",
            )
            if sc3.button("Remettre seuils taille", key=f"t4_sreset_{d['id']}"):
                d["seuil_solde_annuel_ke"] = float(t_def["seuil_solde_defaut_ke"])
                d["seuil_effort_facture_pct"] = float(t_def["seuil_effort_facture_pct"])
                st.rerun()

        b = evaluer_dossier(d)

        # SUIVI MULTI-EXERCICES (N, N+1, N+2)
        with st.expander("Suivi d'exécution dans le temps (comparer le Réalisé N / N+1 / N+2 au Projeté)", expanded=bool(d.get("suivi_actif", False))):
            st.caption("Une fois le dossier voté, revenez ici chaque année pour vérifier si les baisses réelles de factures et de CO2 suivent la courbe prévue :")
            d["suivi_actif"] = st.checkbox(
                "Activer le contrôle des réalisations constatées",
                value=bool(d.get("suivi_actif", False)),
                key=f"t4_sact_{d['id']}",
            )
            if d["suivi_actif"]:
                for j in range(3):
                    row_s = d["suivi_3ans"][j]
                    sc_a, sc_g, sc_e, sc_c = st.columns([1.1, 1.0, 1.0, 1.0])
                    row_s["actif"] = sc_a.checkbox(row_s["Exercice"], value=bool(row_s["actif"]), key=f"t4_sa_{j}_{d['id']}")
                    row_s["ges_t"] = sc_g.number_input(f"GES constatés {row_s['Exercice']} (t/an)", min_value=0.0, value=float(row_s["ges_t"]), step=10.0, key=f"t4_sg_{j}_{d['id']}")
                    row_s["energie_mwh"] = sc_e.number_input(f"Énergie {row_s['Exercice']} (MWh)", min_value=0.0, value=float(row_s["energie_mwh"]), step=25.0, key=f"t4_se_{j}_{d['id']}")
                    row_s["capex_ke"] = sc_c.number_input(f"Travaux payés {row_s['Exercice']} (k€)", min_value=0.0, value=float(row_s["capex_ke"]), step=10.0, key=f"t4_sc_{j}_{d['id']}")

                b = evaluer_dossier(d)
                if b["suivi_comparatif"]:
                    st.dataframe(pd.DataFrame(b["suivi_comparatif"]), use_container_width=True)

        st.markdown("---")
        st.subheader("2. Tableau de bord décisionnel & Éléments de langage pour votre présentation")

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Note normative calibrée", f"{b['score_pondere']:.1f} / 100", f"{b['ecart_seuil']:+.1f} pt vs seuil 65")
        k2.metric("Avis proposé au comité", b["statut"])
        k3.metric("Reste à financer (CAPEX net)", f"{b['capex_net']:.0f} k€", f"Prêt : {b['annuite_ke']:.1f} k€/an ({b['duree_emp']} ans)")
        k4.metric("Vitesse de décarbonation", f"-{b['rythme_reel_annuel_pct']:.2f} %/an", f"Cible SNBC : -{RYTHME_SNBC_ANNUEL_PCT:.1f} %/an")

        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Économies nettes générées", f"{b['flux_exploit_annuel_ke']:+.1f} k€/an", "Sur factures & exploitation")
        s2.metric("Impact budget pendant le prêt", f"{b['solde_annuel_emprunt_ke']:+.1f} k€/an", "Économies moins annuité")
        s3.metric("Poids du prêt / Facture énergie", f"{b['ratio_effort_facture_pct']:.1f} %", f"Facture T0 : {b['facture_t0_ke']:.0f} k€/an")
        s4.metric("Retour sur investissement cumulé", b["annee_equilibre"], f"Trésorerie fin : {b['solde_fin']:+.0f} k€")

        # ENCADRÉ SPÉCIAL PRÉSENTATION ORALE
        st.success("**Ce que vous pouvez dire à l'oral en comité (Synthèse prête à présenter) :**\n\n" + b["pitch_oral"])

        if b["plafond_legal_actif"]:
            st.error("Pourquoi la note est bloquée à 59/100 : au moins une loi applicable est à 'Non' dans l'onglet 3. Expliquez en comité qu'aucun avis positif n'est possible tant que la mise en conformité légale n'est pas intégrée au plan.")
        else:
            st.info(f"**Détail transparent du calcul de la note :** {b['explication_note']}")

        with st.expander("Comprendre le calibrage sectoriel et l'Acteur Étalon (90+/100) utilisés ici", expanded=False):
            ped1, ped2 = st.columns([1.15, 1.0])
            with ped1:
                st.markdown(f"**1. Pourquoi ces pondérations d'axes ?**  \n{b['motif_calibrage']}")
                st.markdown(
                    "**2. Les 3 garde-fous méthodologiques :**\n"
                    "- **Garde-fou légal** : toute infraction ('Non') plafonne la note à 59/100.\n"
                    "- **Garde-fou climatique** : on note l'effort face au rythme scientifique **-4,2 %/an (SNBC)** et non face à l'auto-objectif du dirigeant.\n"
                    "- **Garde-fou financier** : seuil de dette thermique calibré à **{:.0f} k€** selon votre taille et votre facture énergétique.".format(b["seuil_dette_proportionnel_ke"])
                )
            with ped2:
                st.markdown(f"**Acteur Étalon choisi ({b['sous_etalon_nom']}) :**")
                st.write(b["sous_etalon_desc"])
                df_pass = pd.DataFrame([
                    {"Étape du barème": f"Moyenne pondérée des 5 axes ({b['poids_resume']})", "Points": f"{b['score_brut']:.1f}"},
                    {"Étape du barème": f"Pénalité Red Flags ({len(b['red_flags'])} x -9 pt)", "Points": f"-{b['ret_rf']:.1f}"},
                    {"Étape du barème": f"Pénalité Vigilances ({len(b['vigilances'])} x -2 pt, max -12)", "Points": f"-{b['ret_vig']:.1f}"},
                    {"Étape du barème": "Retenue prudence si preuves non vérifiées (-6 pt)", "Points": f"-{b['ret_prv']:.1f}"},
                    {"Étape du barème": "NOTE FINALE SUR 100" + (" (plafonnée)" if b["plafond_legal_actif"] else ""), "Points": f"{b['score_pondere']:.1f} / 100"},
                ])
                st.dataframe(df_pass, use_container_width=True)

        st.markdown("---")
        st.subheader("3. Détail des 5 axes sur 100 (Situation actuelle T0 -> Projetée face à l'Étalon 90+)")
        st.caption("Comment lire ces jauges : chaque barre sur 100 montre le niveau atteint grâce à votre plan d'actions, comparé au point de départ T0 et au score d'un acteur exemplaire (Étalon 90+).")

        ax_left, ax_right = st.columns([1.05, 1.15])
        with ax_left:
            for ax in b["axes_5"]:
                v0 = ax["T0 (/100)"]
                vp = ax["Projeté (/100)"]
                ve = ax["Étalon 90+ (/100)"]
                st.markdown(
                    f"**{ax['Axe']}**  \n"
                    f"Départ T0 : `{v0:.0f}/100` → **Avec plan : `{vp:.0f}/100`** ({ax['Évolution']}) • *Repère Étalon : `{ve:.0f}/100`*"
                )
                st.progress(int(min(100, max(0, round(vp)))))
        with ax_right:
            st.dataframe(pd.DataFrame(b["axes_5"]), use_container_width=True)

        st.markdown("---")
        df_traj_idx = b["df_traj"].set_index("Période")
        g1, g2 = st.columns(2)
        with g1:
            st.subheader("Courbe Carbone (tCO2e / an)")
            st.caption("Compare l'inaction ('Tendanciel'), l'effet réel de vos projets ('Avec décisions'), la courbe idéale des Accords de Paris ('SNBC -4,2%/an') et la promesse de la direction ('Objectif déclaré').")
            cols_c = [
                "Tendanciel (tCO2e)",
                "Avec décisions (tCO2e)",
                "Référentiel SNBC -4,2%/an (tCO2e)",
                "Objectif déclaré (tCO2e)",
            ]
            if b["comp_active"]:
                cols_c.append("Résiduel final (tCO2e)")
            st.line_chart(df_traj_idx[cols_c])
        with g2:
            st.subheader("Courbe Économique & Trésorerie (k€)")
            st.caption("Montre comment les économies d'énergie ('Économies / Coûts') remboursent progressivement l'apport initial et les annuités d'emprunt ('Trésorerie cumulée').")
            st.line_chart(df_traj_idx[["Trésorerie cumulée (k€)", "Économies / Coûts (k€)", "Apport + Emprunt (k€)"]])

        with st.expander("Ouvrir le tableau des chiffres année par année (utile pour répondre aux questions financières précises)"):
            st.dataframe(b["df_traj"], use_container_width=True)

        st.markdown("---")
        st.subheader("4. Les 4 conditions de validation & Alertes d'audit")
        c_col1, c_col2 = st.columns(2)
        with c_col1:
            for c in b["conditions_liste"]:
                st.markdown(f"- {'✅' if c['validee'] else '❌'} **{c['libelle']}** — {c['detail']}")
        with c_col2:
            if b["red_flags"]:
                for rf in b["red_flags"]:
                    st.error(f"Point bloquant (Red Flag) : {rf}")
            else:
                st.success("Aucun point bloquant (Red Flag) détecté.")
            for vg in b["vigilances"]:
                st.warning(f"Point d'attention (Vigilance) : {vg}")

        st.markdown("---")
        st.subheader("5. Rédaction finale & Exports pour le comité")
        st.caption("Ces textes sont pré-rédigés automatiquement à partir de vos chiffres. Vous pouvez les retoucher librement avant de télécharger vos livrables.")

        if not str(d.get("diagnostic_editable") or "").strip():
            d["diagnostic_editable"] = b["diag_defaut"]
        if st.button("Actualiser le diagnostic avec les derniers chiffres", key=f"t4_rg_d_{d['id']}"):
            d["diagnostic_editable"] = b["diag_defaut"]
            st.rerun()
        d["diagnostic_editable"] = st.text_area("1. Diagnostic technique & financier (modifiable)", value=str(d["diagnostic_editable"]), height=140, key=f"t4_ta_d_{d['id']}")

        if not str(d.get("recommandations_editables") or "").strip():
            d["recommandations_editables"] = b["recos_defaut"]
        if st.button("Actualiser les recommandations & aides financières", key=f"t4_rg_r_{d['id']}"):
            d["recommandations_editables"] = b["recos_defaut"]
            st.rerun()
        d["recommandations_editables"] = st.text_area("2. Recommandations & aides mobilisables (modifiable)", value=str(d["recommandations_editables"]), height=115, key=f"t4_ta_r_{d['id']}")

        b_fin = evaluer_dossier(d)
        if not str(d.get("avis_editable") or "").strip():
            d["avis_editable"] = b_fin["avis_defaut"]
        if st.button("Actualiser l'avis expert complet", key=f"t4_rg_a_{d['id']}"):
            d["avis_editable"] = b_fin["avis_defaut"]
            st.rerun()
        d["avis_editable"] = st.text_area("3. Note de synthèse officielle pour le comité (modifiable)", value=str(d["avis_editable"]), height=200, key=f"t4_ta_a_{d['id']}")

        b_exp = evaluer_dossier(d)
        slug = d["nom_cible"].lower().replace(" ", "_")
        ex1, ex2, ex3, ex4 = st.columns(4)
        ex1.download_button("Télécharger la note (.md)", data=b_exp["avis_retenu"].encode("utf-8"), file_name=f"avis_{slug}.md", mime="text/markdown")
        ex2.download_button("Exporter Excel + Lexique (.xlsx)", data=build_excel_export(d, b_exp), file_name=f"archetype_vert_{slug}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        ex3.download_button("Rapport imprimable A4 (.html)", data=build_tbi_ru_html(d, b_exp).encode("utf-8"), file_name=f"TBI_RU_{slug}.html", mime="text/html")
        if ex4.button("Sauvegarder dans Supabase", key=f"t4_sb_{d['id']}"):
            if save_vert_to_supabase(sb_client, d, b_exp):
                st.success("Dossier sauvegardé dans Supabase (archetype_vert).")
            else:
                st.warning("Supabase non configuré ou table absente : vos données restent actives dans votre session.")
