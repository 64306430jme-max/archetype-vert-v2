import html
import io
import json
import os
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

try:
    from supabase import create_client
except Exception:
    create_client = None


st.set_page_config(page_title="Archétype Vert — Audit, Trajectoire & Conformité", layout="wide")

from auth_portail import exiger_connexion

utilisateur = exiger_connexion(
    plateforme_slug="archetype_vert",
    titre_plateforme="ARCHÉTYPE VERT",
)
user_email = (utilisateur.get("email") or "").strip().lower()
est_admin = bool(utilisateur.get("est_admin", False))

NOM_SOLUTION = "Archétype Vert"
SURTITRE_SERIE = "SÉRIE ARCHÉTYPE • AUDIT, TRAJECTOIRE & CONFORMITÉ ENVIRONNEMENTALE"
SIGNATURE_SOLUTION = "Mesurer la trajectoire environnementale face à la SNBC et aux normes. Éclairer chaque arbitrage."
MENTION_IDENTITE = (
    "Archétype Vert — Audit environnemental rétrospectif, à date & prospectif "
    "(Collectivités, Entreprises & ESS) • Calibrage sectoriel, SNBC (-4,2 %/an) & Conformité réglementaire."
)
SEUIL_POSITIF = 65.0
RYTHME_SNBC_ANNUEL_PCT = 4.2
LIBELLE_SOBRIETE_0_CAPEX = "Plan de sobriété & écogestes organisationnels (0 € CAPEX)"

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
            "Équilibre d'exploitation sensible : une charge nette > 10 k€/an ou un passif thermique dépassant 3 années de facture "
            "énergétique pèse rapidement sur la trésorerie. Plusieurs dispositifs lourds (Audit énergie légal, Budget Vert) sont hors seuil obligatoire."
        ),
    },
    "Structure intermédiaire (PME, ETI, ville moyenne / EPCI)": {
        "code": "moyenne",
        "seuil_solde_defaut_ke": -35.0,
        "seuil_effort_facture_pct": 35.0,
        "ratio_dette_facture_max": 3.5,
        "plancher_dette_ke": 500.0,
        "explication": (
            "Capacité d'investissement structurée mais exposée au Décret Tertiaire (>= 1 000 m²) et au Décret BACS. "
            "L'enjeu consiste à couvrir les annuités d'emprunt par les économies d'énergie et les cofinancements (CEE, ADEME, Fonds Vert)."
        ),
    },
    "Grande structure (Grande entreprise, agglomération / métropole)": {
        "code": "grande",
        "seuil_solde_defaut_ke": -120.0,
        "seuil_effort_facture_pct": 45.0,
        "ratio_dette_facture_max": 4.0,
        "plancher_dette_ke": 1500.0,
        "explication": (
            "Assujettissement étendu aux obligations réglementaires (OPERAT, Audit énergétique >= 2 750 MWh/an ou ISO 50001, "
            "CSRD ou Budget Vert I4CE, BACS). L'évaluation porte prioritairement sur la conformité stricte et l'alignement SNBC."
        ),
    },
}

LEXIQUE_PEDAGOGIQUE: List[Tuple[str, str, str]] = [
    (
        "tCO2e (Tonne équivalent CO2)",
        "Unité commune ramenant l'ensemble des gaz à effet de serre (CO2, méthane, gaz fluorés…) à un impact climatique équivalent.",
        "À retenir : 1 tCO2e équivaut approximativement à un aller-retour Paris–New York en avion ou à 5 000 km parcourus en véhicule thermique.",
    ),
    (
        "SNBC & SBTi (-4,2 % / an)",
        "Stratégie Nationale Bas-Carbone (France) et Science Based Targets (Accords de Paris 1,5 °C), fixant un rythme de baisse absolue d'environ 4,2 % par an des émissions.",
        "À retenir : la notation mesure la performance face au rythme normatif officiel de -4,2 %/an, indépendamment de la cible interne fixée par l'entité.",
    ),
    (
        "Sobriété organisationnelle (0 € CAPEX)",
        "Ensemble des mesures structurelles d'usage et d'organisation (consignes thermiques, coupure des veilles, éco-conduite, allongement de durée de vie) réduisant les flux sans investissement matériel.",
        "À retenir : abaisser le chauffage de 1 °C permet environ 7 % d'économie d'énergie ; ces gains améliorent immédiatement l'exploitation sans endettement.",
    ),
    (
        "ACT® (ADEME)",
        "Méthodologie de l'ADEME (« Assessing Low Carbon Transition ») évaluant la cohérence entre les engagements climatiques d'une organisation et ses actions réelles.",
        "À retenir : la démarche vérifie que les décisions opérationnelles et budgétaires génèrent physiquement les réductions d'émissions annoncées.",
    ),
    (
        "CAPEX brut, CAPEX net & OPEX",
        "CAPEX brut : montant total d'investissement. CAPEX net : reste à financer après déduction des aides (CEE, ADEME, Fonds Vert). OPEX : variation annuelle des charges d'exploitation.",
        "À retenir : le CAPEX net mesure l'effort réel à financer ; un OPEX négatif traduit une économie nette annuelle sur les charges de fonctionnement.",
    ),
    (
        "Dette thermique du bâti",
        "Estimation du montant des travaux de remise à niveau énergétique différés sur le patrimoine immobilier (isolation, systèmes thermiques vétustes).",
        "À retenir : ce passif technique expose l'entité à la volatilité du prix de l'énergie ainsi qu'aux sanctions du Décret Tertiaire.",
    ),
    (
        "Effet rebond (Abattement de prudence)",
        "Écart fréquemment observé entre le gain théorique d'une mesure et le gain réel après évolution des usages ou relâchement des pratiques.",
        "À retenir : un abattement prudentiel de 8 à 25 % est appliqué aux gains théoriques afin de sécuriser les projections.",
    ),
    (
        "Décret Tertiaire (OPERAT) & BACS",
        "Décret Tertiaire : réduction énergétique de -40 % d'ici 2030 pour les bâtiments >= 1 000 m² (déclaration OPERAT). BACS : obligation de pilotage automatisé du chauffage/climatisation (GTB).",
        "À retenir : il s'agit d'obligations légales opposables ; toute non-conformité avérée plafonne le score global à 59/100.",
    ),
    (
        "Taxonomie UE & Principe DNSH",
        "Référentiel européen (« Do No Significant Harm » — ne pas causer de préjudice important) garantissant qu'un projet bas-carbone ne dégrade ni l'eau, ni la biodiversité, ni l'économie circulaire.",
        "À retenir : critère d'éligibilité systématiquement requis par les banques et fonds publics pour l'octroi de financements verts.",
    ),
    (
        "ZAN & Loi AGEC",
        "ZAN : Zéro Artificialisation Nette des sols (priorité à la réhabilitation sur l'étalement foncier). Loi AGEC : cadre anti-gaspillage structurant le tri et la valorisation matière.",
        "À retenir : l'évaluation croise la trajectoire carbone avec la préservation des ressources matières et du foncier.",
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
        "cadre_type": "Taxonomie UE / DNSH, CSRD ou standard PME volontaire (VSME), Décret tertiaire, Audit énergie (>= 2 750 MWh), BACS",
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
        LIBELLE_SOBRIETE_0_CAPEX,
        "Bâti, ouvertures & isolation (paramétrique m²)",
        "Parc de véhicules & flotte (paramétrique flotte)",
        "Télétravail & organisation (paramétrique salariés)",
        "Procédés, équipements énergétiques & GTB (paramétrique MWh)",
        "Achats bas-carbone, matières & circularité (paramétrique achats)",
        "Autre décision (saisie libre)",
    ],
    "Collectivité territoriale": [
        LIBELLE_SOBRIETE_0_CAPEX,
        "Rénovation énergétique patrimoine public / écoles (paramétrique m²)",
        "Éclairage public LED & pilotage énergie (paramétrique MWh)",
        "Mobilité douce / pistes cyclables / transports (forfait ajustable)",
        "Renouvellement flotte municipale / technique (paramétrique flotte)",
        "Restauration collective & achats durables (paramétrique achats)",
        "Sobriété foncière / ZAN / réhabilitation friches (forfait ajustable)",
        "Autre décision (saisie libre)",
    ],
    "Structure ESS / Association": [
        LIBELLE_SOBRIETE_0_CAPEX,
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
        "desc": "Impose à tout propriétaire ou exploitant de surfaces tertiaires >= 1 000 m² cumulés une réduction de consommation d'énergie finale de -40 % en 2030 (-50 % en 2040, -60 % en 2050) assortie d'une déclaration annuelle sur OPERAT (ADEME).",
        "seuil_clair": "Seuil d'assujettissement : >= 1 000 m² de surfaces tertiaires (public ou privé). En deçà ou sur bâtiment exclusivement industriel : 'Non applicable'.",
        "manquements": [
            "Déclaration annuelle sur la plateforme OPERAT non effectuée",
            "Année de référence et niveau de consommation cible non définis",
            "Absence de plan d'action chiffré vers -40 % (2030)",
        ],
        "juridique": "Mise en demeure (3 mois), amende administrative jusqu'à 7 500 € par bâtiment et publication publique.",
        "economique": "Dérive des charges énergétiques, perte d'éligibilité à certaines aides publiques et décote patrimoniale.",
        "environnemental": "Maintien d'une intensité énergétique élevée sur le bâti tertiaire.",
    },
    "reg_audit_sme_energie": {
        "label": "Audit énergétique réglementaire (>= 2 750 MWh/an) ou ISO 50001",
        "desc": "Obligation d'audit énergétique quadriennal dès 2 750 MWh/an (2,75 GWh) d'énergie finale consommée, et obligation de Système de Management de l'Énergie certifié ISO 50001 dès 23 600 MWh/an.",
        "seuil_clair": "Seuil d'assujettissement : >= 2 750 MWh/an toutes énergies confondues. En deçà : 'Non applicable' (démarche volontaire).",
        "manquements": [
            "Audit énergétique réglementaire non réalisé ou expiré (> 4 ans)",
            "Périmètre couvert inférieur à 80 % de la facture énergétique",
            "Absence de plan de suivi des actions issues de l'audit",
        ],
        "juridique": "Sanction administrative pouvant atteindre 2 % du chiffre d'affaires HT (4 % en cas de récidive).",
        "economique": "Gisements d'efficacité énergétique à temps de retour court (10 à 20 %) non captés.",
        "environnemental": "Surconsommations persistantes sur les procédés, utilités et usages thermiques.",
    },
    "reg_decret_bacs": {
        "label": "Décret BACS (pilotage automatisé CVC — GTB)",
        "desc": "Impose l'installation d'un système d'automatisation et de contrôle des bâtiments (GTB classe A ou B) sur les équipements de chauffage/climatisation/ventilation des bâtiments tertiaires.",
        "seuil_clair": "Seuil d'assujettissement : obligatoire depuis 2025 si puissance CVC > 290 kW ; échéance au 1er janvier 2030 entre 70 kW et 290 kW (sauf ROI > 10 ans démontré). Moins de 70 kW : 'Non applicable'.",
        "manquements": [
            "Système de pilotage GTB classe A/B absent sur équipements > 290 kW (ou non planifié d'ici 2030 pour > 70 kW)",
            "Absence de suivi des dérives ou de programmation horaire",
            "Absence d'étude économique justifiant une dérogation (ROI > 10 ans)",
        ],
        "juridique": "Non-conformité réglementaire lors des contrôles techniques et exposition contractuelle bailleur/preneur.",
        "economique": "Surconsommation d'exploitation de 15 à 25 % hors plages d'occupation.",
        "environnemental": "Émissions évitables liées au fonctionnement continu des systèmes CVC.",
    },
    "reg_taxonomie_dnsh": {
        "label": "Taxonomie européenne & principe DNSH (« Absence de préjudice important »)",
        "desc": "Grille d'analyse européenne mobilisée par les établissements bancaires, Bpifrance, la Banque des Territoires et l'État (Fonds Vert) vérifiant qu'un investissement bas-carbone ne dégrade ni l'eau, ni la biodiversité, ni la circularité.",
        "seuil_clair": "Critère requis lors de la sollicitation de financements fléchés verts, subventions publiques ou reporting extra-financier.",
        "manquements": [
            "Absence de revue DNSH (eau, biodiversité, recyclabilité, pollution) sur les investissements",
            "Absence de fiches techniques fournisseurs / justificatifs associés",
            "Risque d'impact négatif collatéral non documenté",
        ],
        "juridique": "Risque de contestation d'allégations environnementales (directive EmpCo / greenwashing).",
        "economique": "Accès restreint ou non bonifié aux prêts verts et subventions publiques.",
        "environnemental": "Risque de transfert d'impact environnemental vers l'eau, les sols ou les déchets.",
    },
    "reg_cadre_specifique": {
        "label": "Gouvernance & reporting (Budget Vert >= 3 500 hab., CSRD/VSME, ESUS)",
        "desc": "Intégration des enjeux climatiques dans les organes et documents officiels : annexe 'Budget Vert' au compte administratif pour les collectivités >= 3 500 habitants (et SPASER), reporting CSRD ou norme volontaire VSME pour les entreprises, bilan ESUS pour l'ESS.",
        "seuil_clair": "Obligatoire pour les collectivités >= 3 500 hab. (Budget Vert), grandes entreprises (CSRD) et structures ESUS. Recommandé via le standard VSME pour les TPE/PME.",
        "manquements": [
            "Annexe Budget Vert (>= 3 500 hab.) ou reporting extra-financier non établi",
            "Absence d'indicateurs climat/énergie suivis annuellement en gouvernance",
            "Arbitrages budgétaires réalisés sans évaluation d'impact carbone",
        ],
        "juridique": "Irrégularité documentaire (collectivités >= 3 500 hab. / entités soumises CSRD).",
        "economique": "Déclassement sur les marchés publics et appels d'offres privés intégrant des clauses RSE/carbone.",
        "environnemental": "Déconnexion entre la stratégie financière et la trajectoire environnementale.",
    },
}


# =============================================================================
# STYLE & BANDEAU BLEU INSTITUTIONNEL SÉRIE ARCHÉTYPE
# =============================================================================
def inject_archetype_styles() -> None:
    st.markdown(
        """
        <style>
          .arch-banner {
            background: linear-gradient(135deg, #172554 0%, #1e3a8a 60%, #1d4ed8 100%);
            color: #ffffff;
            padding: 20px 26px;
            border-radius: 12px;
            border-left: 6px solid #34d399;
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.12);
            margin-bottom: 18px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 18px;
            flex-wrap: wrap;
          }
          .arch-kicker {
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: #93c5fd;
            margin-bottom: 4px;
          }
          .arch-title {
            font-size: 24px;
            font-weight: 800;
            color: #ffffff;
            margin: 0 0 6px 0;
            line-height: 1.2;
          }
          .arch-sub {
            font-size: 13px;
            color: #dbeafe;
            margin: 0;
            line-height: 1.45;
          }
          .arch-kpi-box {
            background: rgba(255, 255, 255, 0.10);
            border: 1px solid rgba(191, 219, 254, 0.30);
            border-radius: 10px;
            padding: 12px 18px;
            text-align: right;
            min-width: 230px;
          }
          .arch-score {
            font-size: 26px;
            font-weight: 800;
            color: #ffffff;
            line-height: 1.1;
          }
          .arch-delta {
            font-size: 12px;
            color: #bfdbfe;
            margin-top: 3px;
          }
          .arch-badge {
            display: inline-block;
            margin-top: 6px;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 11.5px;
            font-weight: 700;
            background: #ecfdf5;
            color: #065f46;
          }
          .arch-badge-warn {
            background: #fffbeb;
            color: #92400e;
          }
          .arch-badge-ko {
            background: #fef2f2;
            color: #991b1b;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_archetype_banner(
    titre: str,
    sous_titre: str,
    score: Optional[float] = None,
    ecart: Optional[float] = None,
    statut: Optional[str] = None,
) -> None:
    t_esc = html.escape(titre)
    st_esc = html.escape(sous_titre)
    kicker_esc = html.escape(f"{SURTITRE_SERIE} — {NOM_SOLUTION.upper()}")

    right_html = ""
    if score is not None and ecart is not None and statut is not None:
        st_clean = html.escape(statut)
        badge_cls = "arch-badge"
        if "Vigilance" in statut or "condition" in statut:
            badge_cls = "arch-badge arch-badge-warn"
        elif "Défavorable" in statut or "Non conforme" in statut:
            badge_cls = "arch-badge arch-badge-ko"
        right_html = (
            f"<div class='arch-kpi-box'>"
            f"<div class='arch-score'>{score:.1f} <span style='font-size:15px;font-weight:600;color:#bfdbfe;'>/ 100</span></div>"
            f"<div class='arch-delta'>Écart vs seuil 65 : {ecart:+.1f} pt</div>"
            f"<div class='{badge_cls}'>Avis : {st_clean}</div>"
            f"</div>"
        )

    st.markdown(
        f"<div class='arch-banner'>"
        f"<div style='flex:1;min-width:280px;'>"
        f"<div class='arch-kicker'>{kicker_esc}</div>"
        f"<div class='arch-title'>{t_esc}</div>"
        f"<div class='arch-sub'>{st_esc}</div>"
        f"</div>"
        f"{right_html}"
        f"</div>",
        unsafe_allow_html=True,
    )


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
    naf_clean = str(code_naf).strip()[:2]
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
            f"Calibrage Tertiaire / Services / Commerce (NAF {code_naf}) : pondération équilibrée incluant 20 % sur les achats, "
            f"déchets et sobriété immobilière et 20 % sur la conformité tertiaire."
        )
    return poids, motif


def recommander_applicabilite_normes(dossier: Dict[str, Any]) -> Dict[str, Tuple[str, str]]:
    profil = dossier["profil_entite"]
    t_code = TAILLES_STRUCTURE[normalize_taille(dossier.get("taille_structure", ""))]["code"]
    en_mwh = s_float(dossier.get("energie_t0_mwh"), 0.0)

    res: Dict[str, Tuple[str, str]] = {}

    if t_code == "petite" and en_mwh < 150.0:
        res["reg_decret_tertiaire"] = (
            "Non applicable",
            f"Avec {en_mwh:.0f} MWh/an et un gabarit Petite structure, le patrimoine tertiaire est probablement inférieur à 1 000 m² (si surface cumulée < 1 000 m² : 'Non applicable').",
        )
    else:
        res["reg_decret_tertiaire"] = (
            "Partiel",
            f"Gabarit intermédiaire/grand ou consommation significative ({en_mwh:.0f} MWh/an) : dès 1 000 m² tertiaires, la déclaration OPERAT et la trajectoire -40 % (2030) s'appliquent.",
        )

    if profil != "Entreprise (PME / ETI)" and t_code == "petite":
        res["reg_audit_sme_energie"] = (
            "Non applicable",
            "Petite collectivité / association sous le seuil de 2 750 MWh/an : hors obligation légale d'audit énergétique.",
        )
    elif en_mwh < 2750.0 and t_code != "grande":
        res["reg_audit_sme_energie"] = (
            "Non applicable",
            f"Consommation déclarée ({en_mwh:.0f} MWh/an) inférieure au seuil réglementaire de 2 750 MWh/an : hors obligation légale.",
        )
    elif en_mwh >= 23600.0:
        res["reg_audit_sme_energie"] = (
            "Partiel",
            f"Consommation >= 23 600 MWh/an ({en_mwh:.0f} MWh/an) : Système de Management de l'Énergie ISO 50001 requis.",
        )
    else:
        res["reg_audit_sme_energie"] = (
            "Partiel",
            f"Consommation >= 2 750 MWh/an ({en_mwh:.0f} MWh/an) ou grande entité : audit énergétique réglementaire quadriennal requis.",
        )

    if t_code == "petite" and en_mwh < 250.0:
        res["reg_decret_bacs"] = (
            "Non applicable",
            "Puissance CVC probablement inférieure à 70 kW : hors périmètre du Décret BACS.",
        )
    else:
        res["reg_decret_bacs"] = (
            "Partiel",
            "Échéances légales : GTB obligatoire si puissance CVC > 290 kW, et au 1er janvier 2030 entre 70 kW et 290 kW.",
        )

    res["reg_taxonomie_dnsh"] = (
        "Partiel",
        "Attendu par les partenaires financiers (banques, Bpifrance, Banque des Territoires, Fonds Vert, ADEME) sur tout dossier d'investissement fléché vert.",
    )

    if profil == "Collectivité territoriale" and t_code == "petite":
        res["reg_cadre_specifique"] = (
            "Non applicable",
            "Commune < 3 500 habitants : annexe 'Budget Vert' non obligatoire réglementairement (démarche volontaire valorisable).",
        )
    elif profil == "Entreprise (PME / ETI)" and t_code in ("petite", "moyenne"):
        res["reg_cadre_specifique"] = (
            "Partiel",
            "Hors périmètre CSRD obligatoire des grandes entreprises, mais référentiel volontaire PME (VSME) recommandé vis-à-vis des banques et donneurs d'ordres.",
        )
    else:
        res["reg_cadre_specifique"] = (
            "Partiel",
            "Cadre réglementaire applicable au statut (Budget Vert >= 3 500 hab. & SPASER, CSRD ou reporting ESUS).",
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
                "reg_decret_bacs": ["Absence de suivi des dérives ou de programmation horaire"],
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


def load_vert_from_supabase(client: Any, owner_email: str) -> Optional[List[Dict[str, Any]]]:
    if client is None or not owner_email:
        return None
    try:
        resp = (
            client.table("sauvegardes_outils")
            .select("id, nom_dossier, donnees, updated_at")
            .eq("plateforme_slug", "archetype_vert")
            .eq("owner_email", owner_email.strip().lower())
            .order("updated_at", desc=True)
            .execute()
        )
        rows = getattr(resp, "data", None)
        if not rows:
            return None
        dossiers: List[Dict[str, Any]] = []
        for idx, r in enumerate(rows):
            p = r.get("donnees")
            if isinstance(p, dict) and (p.get("nom_cible") or r.get("nom_dossier")):
                p.setdefault("nom_cible", r.get("nom_dossier"))
                p["id"] = str(r.get("id", p.get("id", f"v-{idx+1}")))
                dossiers.append(sanitize_dossier(p, idx + 1))
        return dossiers if dossiers else None
    except Exception:
        return None


def save_vert_to_supabase(client: Any, owner_email: str, dossier: Dict[str, Any]) -> bool:
    if client is None or not owner_email:
        return False
    payload_clean = json.loads(json.dumps(dossier, default=str))
    row = {
        "plateforme_slug": "archetype_vert",
        "owner_email": owner_email.strip().lower(),
        "nom_dossier": str(dossier["nom_cible"]).strip(),
        "donnees": payload_clean,
        "updated_at": datetime.utcnow().isoformat(),
    }
    try:
        client.table("sauvegardes_outils").upsert(
            row, on_conflict="plateforme_slug,owner_email,nom_dossier"
        ).execute()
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
            f"Écart d'exécution (risque de greenwashing) : les décisions retenues (-{red_reelle_pct:.1f} %) ne couvrent pas l'objectif affiché (-{obj_declare_pct:.0f} %)."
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
    bonus_ress = 7.0 if any(k in str(x.get("type_decision", "")).lower() for x in liste_dec for k in ("circulaire", "réemploi", "foncier", "achats", "sobriété")) else 0.0
    axe_ress_proj = min(95.0, axe_ress_t0 + bonus_ress)

    axe_preuves_t0 = 85.0 if preuves_ok else 45.0
    axe_preuves_proj = 90.0 if (preuves_ok and abs(red_reelle_pct - obj_declare_pct) <= 8.0) else (80.0 if preuves_ok else 50.0)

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
    annee_equilibre: Optional[str] = "Immédiat (0 € CAPEX)" if (capex_net == 0 and flux_exploit_annuel_ke > 0) else None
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
        f"- [Alignement SNBC & Étalon] Tendre vers le référentiel '{sous_etalon_nom}' en combinant sobriété d'usage (0 € CAPEX) et réduction à la source avant toute compensation.\n"
        f"- [Soutenabilité & aides publiques] Mobiliser {p_info['leviers_fin']} lorsque des investissements matériels complètent l'effort de sobriété."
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

    synthese_retenir = (
        f"• SITUATION INITIALE (T0) : « {dossier['nom_cible']} » présente une empreinte de {ges_t0:.0f} tCO2e/an et une facture énergétique d'environ {facture_t0_ke:.0f} k€/an ({source_donnees}).\n"
        f"• TRAJECTOIRE & CRÉDIBILITÉ : Objectif affiché de -{obj_declare_pct:.0f} % ({source_obj}). Les {len(liste_dec)} action(s) modélisées génèrent une baisse nette de {ges_evites:.1f} tCO2e/an, soit -{red_reelle_pct:.1f} % (-{rythme_reel_annuel_pct:.2f} %/an face au repère normatif SNBC de -4,2 %/an).\n"
        f"• ÉQUILIBRE FINANCIER : Investissement net après aides de {capex_net:.0f} k€ (annuité d'emprunt de {annuite_ke:.1f} k€/an rapportée à {flux_exploit_annuel_ke:+.1f} k€/an d'économies d'exploitation, soit un solde annuel de {solde_annuel_emprunt_ke:+.1f} k€/an).\n"
        f"• CONCLUSION D'AUDIT : Note normative calibrée de {score_pondere:.1f}/100 — Orientation « {statut} » ({len(red_flags)} point(s) bloquant(s), {len(vigilances)} point(s) de vigilance)."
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
        "synthese_retenir": synthese_retenir,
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
    df_lex = pd.DataFrame([{"Terme": t, "Définition": d_txt, "Point clé à retenir": c_txt} for t, d_txt, c_txt in LEXIQUE_PEDAGOGIQUE])
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_synth.to_excel(writer, sheet_name="Synthese", index=False)
        b["df_traj"].to_excel(writer, sheet_name="Trajectoire_Annuelle", index=False)
        df_dec.to_excel(writer, sheet_name="Decisions", index=False)
        pd.DataFrame(b["controles_reg"]).to_excel(writer, sheet_name="Risques_Reglementaires", index=False)
        pd.DataFrame(b["axes_5"]).to_excel(writer, sheet_name="5_Axes_Etalon", index=False)
        df_lex.to_excel(writer, sheet_name="Lexique_Methodologie", index=False)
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
    synthese_html = html.escape(b["synthese_retenir"]).replace("\n", "<br>")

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
  .hdr {{ display: flex; justify-content: space-between; align-items: center; background: #1e3a8a; border-left: 6px solid #34d399; color: #fff; padding: 14px 18px; border-radius: 8px; margin-bottom: 12px; }}
  .box {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 12px; background: #f8fafc; margin-bottom: 10px; }}
  h2 {{ margin: 0 0 6px 0; font-size: 12px; color: #1e3a8a; text-transform: uppercase; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 10px; background: #fff; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px; text-align: left; vertical-align: top; }}
  th {{ background: #e2e8f0; }}
</style></head><body>
  <div class="hdr">
    <div>
      <div style="font-size:10px;color:#93c5fd;font-weight:700;text-transform:uppercase;">SÉRIE ARCHÉTYPE • {html.escape(NOM_SOLUTION.upper())} — RAPPORT TBI-RU</div>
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
    <h2>À retenir — Synthèse exécutive du dossier</h2>
    <div>{synthese_html}</div>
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
# INITIALISATION, STYLE & BARRE LATÉRALE
# =============================================================================
inject_archetype_styles()

if "dossiers_vert" not in st.session_state or st.session_state.get("vert_owner_email") != user_email:
    sb_init = init_supabase_client()
    loaded = load_vert_from_supabase(sb_init, user_email)
    st.session_state.dossiers_vert = loaded if loaded else default_dossiers_vert()
    st.session_state.vert_owner_email = user_email
    st.session_state.active_vert_id = st.session_state.dossiers_vert[0]["id"]

if "active_vert_id" not in st.session_state:
    st.session_state.active_vert_id = st.session_state.dossiers_vert[0]["id"]

sb_client = init_supabase_client()
st.sidebar.markdown(
    "<div style='background:#1e3a8a;color:#fff;padding:12px 14px;border-radius:8px;border-left:4px solid #34d399;margin-bottom:10px;'>"
    "<div style='font-size:10px;color:#93c5fd;font-weight:700;letter-spacing:0.06em;'>SÉRIE ARCHÉTYPE</div>"
    f"<div style='font-size:18px;font-weight:800;'>{html.escape(NOM_SOLUTION)}</div>"
    f"<div style='font-size:11.5px;color:#dbeafe;margin-top:3px;'>{html.escape(SIGNATURE_SOLUTION)}</div>"
    "</div>",
    unsafe_allow_html=True,
)
if sb_client is not None:
    st.sidebar.success(f"Sauvegarde active ({user_email})")
else:
    st.sidebar.info("Mode Démo Local actif")

dossiers_all = st.session_state.dossiers_vert
labels_map = {x["id"]: x["nom_cible"] for x in dossiers_all}
cur_idx = next((i for i, x in enumerate(dossiers_all) if x["id"] == st.session_state.active_vert_id), 0)
sel_id = st.sidebar.selectbox("Dossier actif", options=[x["id"] for x in dossiers_all], format_func=lambda x: labels_map.get(x, x), index=cur_idx)
st.session_state.active_vert_id = sel_id

vue_active = st.sidebar.radio(
    "Navigation",
    options=["Audit & Simulation", "Portefeuille multi-profils", "Référentiel méthodologique & Lexique"],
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

with st.sidebar.expander("Lexique réglementaire & technique"):
    st.markdown(
        "- **SNBC (-4,2 %/an)** : rythme national de baisse GES aligné sur les Accords de Paris.\n"
        "- **Sobriété (0 € CAPEX)** : consignes thermiques (-1 °C ≈ -7 % conso), extinction, éco-conduite.\n"
        "- **OPERAT (Décret Tertiaire)** : -40 % d'énergie d'ici 2030 pour les bâtiments >= 1 000 m².\n"
        "- **Audit énergie** : obligatoire dès **2 750 MWh/an** consommés.\n"
        "- **BACS (GTB)** : pilotage CVC automatisé (> 290 kW actif ; > 70 kW en 2030).\n"
        "- **DNSH** : absence de préjudice collatéral sur l'eau, les sols ou la biodiversité.\n"
        "- **CAPEX net** : investissement après déduction des aides (CEE, ADEME, Fonds Vert).\n"
        "- **Effet rebond** : abattement de prudence appliqué aux gains théoriques."
    )

if est_admin and sb_client is not None:
    with st.sidebar.expander("🛡️ Admin — Tous les dossiers"):
        try:
            tous_adm = (
                sb_client.table("sauvegardes_outils")
                .select("id, owner_email, nom_dossier, updated_at")
                .eq("plateforme_slug", "archetype_vert")
                .order("updated_at", desc=True)
                .execute()
                .data
                or []
            )
            if not tous_adm:
                st.caption("Aucun dossier enregistré sur Archétype Vert.")
            else:
                df_adm = pd.DataFrame(tous_adm)[["owner_email", "nom_dossier"]].rename(
                    columns={"owner_email": "Propriétaire", "nom_dossier": "Dossier"}
                )
                st.dataframe(df_adm, use_container_width=True, hide_index=True)
                libelles_adm = [f"{r['nom_dossier']} ({r['owner_email']})" for r in tous_adm]
                cible_adm = st.selectbox("Purger un dossier :", libelles_adm, key="adm_purge_vert_sel")
                if st.button("🗑️ Purger ce dossier", key="adm_purge_vert_btn"):
                    idx_adm = libelles_adm.index(cible_adm)
                    sb_client.table("sauvegardes_outils").delete().eq("id", tous_adm[idx_adm]["id"]).execute()
                    st.success("Dossier purgé.")
                    st.rerun()
        except Exception as exc:
            st.caption(f"Lecture admin indisponible : {exc}")

st.sidebar.markdown("---")
st.sidebar.caption(MENTION_IDENTITE)


# =============================================================================
# VUE 3 : RÉFÉRENTIEL MÉTHODOLOGIQUE & LEXIQUE
# =============================================================================
if vue_active == "Référentiel méthodologique & Lexique":
    render_archetype_banner(
        "Référentiel méthodologique & Lexique",
        "Principes directeurs de la notation normative, calibrage sectoriel et définitions réglementaires.",
    )

    st.subheader("1. Principes directeurs de la notation")
    st.markdown(
        "L'évaluation dépasse les seules intentions déclaratives en croisant trois niveaux de contrôle indépendants :\n"
        "1. **Conformité réglementaire (Plancher légal)** : vérification des obligations opposables selon la taille et l'énergie consommée (plafonnement automatique à **59/100** en cas de non-conformité bloquante).\n"
        "2. **Alignement climatique normatif (SNBC -4,2 %/an)** : mesure de l'impact physique des actions (sobriété à 0 € CAPEX et/ou investissements) face à la trajectoire nationale bas-carbone.\n"
        "3. **Soutenabilité économique & budgétaire** : mise en regard des annuités d'emprunt et du CAPEX net avec les économies d'exploitation générées."
    )

    st.subheader("2. Règles de calibrage (Gabarit & Secteur d'activité)")
    c_g1, c_g2 = st.columns(2)
    with c_g1:
        st.markdown("**Calibrage selon le gabarit de l'entité**")
        for k_t, v_t in TAILLES_STRUCTURE.items():
            st.markdown(f"- **{k_t}** : {v_t['explication']}")
    with c_g2:
        st.markdown("**Pondération des 5 axes selon le secteur (Code NAF & Profil)**")
        st.markdown(
            "- **Industrie / Transport / Fort consommateur** : priorité sur Carbone (35 %) + Énergie (30 %).\n"
            "- **Tertiaire / Services / Commerce** : équilibre Carbone (30 %), Énergie (20 %), Normes (20 %), Achats/Ressources (20 %).\n"
            "- **Collectivité territoriale** : pondération renforcée sur Patrimoine/Énergie (25 %) et Conformité publique/Budget Vert (25 %).\n"
            "- **Structure ESS / Association** : valorisation du Réemploi/Sobriété (25 %) et des Preuves d'impact (15 %)."
        )

    st.subheader("3. Lexique réglementaire, technique et financier")
    for terme, defin, retenir in LEXIQUE_PEDAGOGIQUE:
        st.markdown(f"**{terme}**  \n{defin}  \n*{retenir}*")
        st.markdown("---")


# =============================================================================
# VUE 2 : PORTEFEUILLE MULTI-PROFILS
# =============================================================================
elif vue_active == "Portefeuille multi-profils":
    render_archetype_banner(
        f"{NOM_SOLUTION} — Portefeuille comparatif",
        "Vue consolidée des dossiers audités sur la grille normative (SNBC -4,2 %/an, planchers légaux & calibrage par gabarit).",
    )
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
# VUE 1 : AUDIT & SIMULATION (AVEC BANDEAU BLEU SIGNATURE)
# =============================================================================
else:
    idx_d = next((i for i, x in enumerate(st.session_state.dossiers_vert) if x["id"] == st.session_state.active_vert_id), 0)
    d = sanitize_dossier(st.session_state.dossiers_vert[idx_d], idx_d + 1)
    st.session_state.dossiers_vert[idx_d] = d
    bilan_top = evaluer_dossier(d)

    sous_titre_dossier = (
        f"{d['profil_entite']} • {bilan_top['taille_lbl'].split(' (')[0]} • "
        f"NAF {d['code_naf']} (CP {d['code_postal']}) • "
        f"Source : {bilan_top['source_donnees']} ({'Preuves validées' if d['preuves_validees'] else 'À auditer'})"
    )
    render_archetype_banner(
        titre=d["nom_cible"],
        sous_titre=sous_titre_dossier,
        score=bilan_top["score_pondere"],
        ecart=bilan_top["ecart_seuil"],
        statut=bilan_top["statut"],
    )

    t1, t2, t3, t4 = st.tabs([
        "1. Profil, Gabarit & Données (T0)",
        "2. Plan d'Actions & Trajectoire Cible",
        "3. Conformité & Seuils Réglementaires",
        "4. Synthèse, Soutenabilité & Avis Comité",
    ])

    # -------------------------------------------------------------------------
    # ONGLET 1 : IDENTITÉ, TAILLE, MÉTIER & DONNÉES DE DÉPART
    # -------------------------------------------------------------------------
    with t1:
        with st.expander("Note méthodologique — Périmètre et sources de données", expanded=False):
            st.markdown(
                "- **À retenir sur le calibrage :** le couple *Profil / Gabarit / Code NAF* ajuste automatiquement les seuils de tolérance financière, le niveau critique de dette thermique ainsi que les obligations réglementaires applicables.\n"
                "- **À retenir sur les modes d'entrée :** le diagnostic accepte soit un **Bilan GES existant (1)**, soit une reconstitution par **analyse comptable FEC/Excel (2)**, soit une **conversion physique des factures d'énergie et carburants (3)**.\n"
                "- **À retenir sur la fiabilité :** la validation des pièces justificatives distingue un dossier audité d'une estimation préliminaire (abattement prudentiel de -6 points tant que les preuves restent à consolider)."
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
            "Référentiel Étalon (90+/100) de comparaison :",
            etalons_profil,
            index=etalons_profil.index(cur_et) if cur_et in etalons_profil else 0,
            key=f"t1_set_{d['id']}",
        )

        st.info(f"**Paramètres du gabarit sélectionné :** {TAILLES_STRUCTURE[d['taille_structure']]['explication']}")

        cur_m = d.get("methode_saisie", METHODES_SAISIE[2])
        d["methode_saisie"] = st.radio(
            "Mode d'alimentation des données initiales :",
            METHODES_SAISIE,
            index=METHODES_SAISIE.index(cur_m) if cur_m in METHODES_SAISIE else 2,
            horizontal=True,
            key=f"t1_meth_{d['id']}",
        )
        if d["methode_saisie"] == METHODES_SAISIE[0] and "Estimation" in str(d.get("source_donnees", "")):
            d["source_donnees"] = "Bilan GES diagnostiqueur"

        if d["methode_saisie"] == METHODES_SAISIE[1]:
            st.markdown("#### Import de la balance comptable ou du FEC (.csv / .xlsx)")
            st.caption("Méthode : identification automatique des comptes d'énergie (6061), achats matières (601/602), fret et déplacements (624/625) et immobilisations (21x) selon les ratios monétaires ADEME.")
            up_file = st.file_uploader("Sélectionner un fichier comptable", type=["csv", "xlsx", "xls"], key=f"t1_up_{d['id']}")
            d["taux_evol_activite_pct"] = st.slider("Évolution annuelle moyenne de l'activité sur 3 ans (%)", -15.0, 20.0, float(d["taux_evol_activite_pct"]), 1.0, key=f"t1_evc_{d['id']}")
            if up_file is not None:
                df_res, total_ges_fec, err_msg = analyser_fichier_comptable(up_file)
                if err_msg:
                    st.error(err_msg)
                elif df_res is not None:
                    st.dataframe(df_res, use_container_width=True)
                    st.success(f"Estimation comptable obtenue : {total_ges_fec:.1f} tCO2e / an.")
                    if st.button("Appliquer ce résultat aux 3 horizons", key=f"t1_bfec_{d['id']}"):
                        d["ges_brut_t0_t"] = total_ges_fec
                        d["source_donnees"] = f"Import comptable ({up_file.name})"
                        ev = d["taux_evol_activite_pct"]
                        f_n1 = 1.0 / (1.0 + ev / 100.0) if (1.0 + ev / 100.0) > 0.2 else 1.0
                        d["ges_retro_n1_t"] = round(total_ges_fec * f_n1, 1)
                        d["ges_retro_n3_t"] = round(total_ges_fec * (f_n1 ** 3), 1)
                        d["preuves_validees"] = False
                        st.rerun()

        elif d["methode_saisie"] == METHODES_SAISIE[2]:
            st.markdown("#### Conversion à partir des factures énergétiques et flux d'activité")
            st.caption("Facteurs d'émission France par défaut : Électricité ~55 kgCO2e/MWh, Gaz naturel ~227 kgCO2e/MWh, Carburant routier ~2,7 kgCO2e/litre.")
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

            d["taux_evol_activite_pct"] = st.slider("Évolution annuelle moyenne sur 3 ans (%) — reconstitution N-3 et N-1", -15.0, 20.0, float(d["taux_evol_activite_pct"]), 1.0, key=f"t1_evf_{d['id']}")
            ges_est = estimer_ges_activite(d)
            en_est = round(float(d["est_elec_mwh"]) + float(d["est_gaz_mwh"]), 1)
            st.write(f"**Volume estimé :** **{ges_est:.1f} tCO2e/an** et **{en_est:.0f} MWh/an** d'énergie stationnaire.")
            if st.button("Appliquer ces données aux 3 horizons", key=f"t1_bfac_{d['id']}"):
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
        st.markdown("#### Consolidation des 3 horizons temporels")
        b_seuil_info = evaluer_dossier(d)
        h1, h2, h3 = st.columns(3)
        with h1:
            st.markdown("**1. Rétrospectif (N-3 -> N-1)**")
            st.caption("Mesure de la dynamique historique avant plan d'action.")
            d["ges_retro_n3_t"] = st.number_input("Émissions historiques N-3 (tCO2e/an)", min_value=0.0, value=float(d["ges_retro_n3_t"]), step=20.0, key=f"t1_n3_{d['id']}")
            d["ges_retro_n1_t"] = st.number_input("Émissions historiques N-1 (tCO2e/an)", min_value=0.0, value=float(d["ges_retro_n1_t"]), step=20.0, key=f"t1_n1_{d['id']}")
        with h2:
            st.markdown("**2. État initial à date (T0)**")
            st.caption(f"Seuil critique de dette thermique calibré : **{b_seuil_info['seuil_dette_proportionnel_ke']:.0f} k€**.")
            d["ges_brut_t0_t"] = st.number_input("Émissions brutes T0 (tCO2e/an)", min_value=0.0, value=float(d["ges_brut_t0_t"]), step=20.0, key=f"t1_t0_{d['id']}")
            d["energie_t0_mwh"] = st.number_input("Consommation énergétique T0 (MWh/an)", min_value=0.0, value=float(d["energie_t0_mwh"]), step=50.0, key=f"t1_et0_{d['id']}")
            d["prix_energie_eur_mwh"] = st.number_input("Coût moyen de l'énergie (€/MWh)", min_value=0.0, value=float(d["prix_energie_eur_mwh"]), step=5.0, key=f"t1_pm_{d['id']}")
            d["dette_thermique_ke"] = st.number_input("Dette thermique du bâti (k€)", min_value=0.0, value=float(d["dette_thermique_ke"]), step=50.0, key=f"t1_dt_{d['id']}")
        with h3:
            st.markdown("**3. Horizon prospectif & Indicateurs terrain**")
            st.caption("Horizon usuel : 5 à 7 ans (entreprises/ESS) ou 7 à 10 ans (collectivités).")
            d["horizon_ans"] = st.number_input("Horizon de projection (années)", 1, 20, int(d["horizon_ans"]), 1, key=f"t1_hor_{d['id']}")
            d["part_verte_depenses_pct"] = st.slider("Part verte des investissements (%)", 0.0, 100.0, float(d["part_verte_depenses_pct"]), 1.0, key=f"t1_pverte_{d['id']}")
            d["taux_valorisation_dechets_pct"] = st.slider("Valorisation matière des déchets (%)", 0.0, 100.0, float(d["taux_valorisation_dechets_pct"]), 1.0, key=f"t1_vd_{d['id']}")
            d["sobriete_fonciere_pct"] = st.slider("Indice de sobriété foncière — ZAN (%)", 0.0, 100.0, float(d["sobriete_fonciere_pct"]), 1.0, key=f"t1_sf_{d['id']}")

        with st.expander("Qualification par questionnaire : valorisation des déchets & sobriété foncière (toutes structures)"):
            st.caption("Permet d'estimer ces deux indicateurs en l'absence de reporting consolidé.")
            qt1, qt2 = st.columns(2)
            with qt1:
                qd_tri = st.selectbox(
                    "1. Tri, réemploi & valorisation des flux courants :",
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
                    "3. Politique immobilière & foncière :",
                    [
                        "Extensions neuves sur foncier non bâti avec faible optimisation",
                        "Arbitrage mixte selon opportunités / contraintes d'activité",
                        "Priorité donnée aux locaux existants, à la mutualisation ou réhabilitation",
                        "Sobriété foncière exemplaire (zéro artificialisation / réhabilitation de friches)",
                    ],
                    index=2,
                    key=f"t1_qf1_{d['id']}",
                )
                qf_trac = st.selectbox(
                    "4. Niveau de traçabilité documentaire :",
                    [
                        "Observation terrain non documentée",
                        "Factures ou attestations prestataires partielles",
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

            st.write(f"**Estimation issue du questionnaire :** Valorisation déchets = **{valo_est:.0f} %** (repère Loi AGEC >= 70 %) | Sobriété foncière = **{sob_est:.0f} %**.")
            if st.button("Appliquer ces estimations aux indicateurs terrain", key=f"t1_bqterr_{d['id']}"):
                d["taux_valorisation_dechets_pct"] = valo_est
                d["sobriete_fonciere_pct"] = sob_est
                d["source_terrain"] = f"Questionnaire terrain ({qf_trac})"
                if "Tableaux de suivi" not in qf_trac:
                    d["preuves_validees"] = False
                st.rerun()

    # -------------------------------------------------------------------------
    # ONGLET 2 : DÉCISIONS CONCRÈTES (DONT SOBRIÉTÉ 0 € CAPEX), AMBITION & COMPENSATION
    # -------------------------------------------------------------------------
    with t2:
        ev_live = evaluer_dossier(d)
        with st.expander("Note méthodologique — Articulation entre sobriété, investissements et cible affichée", expanded=False):
            st.markdown(
                "- **À retenir sur les efforts sans investissement :** le module *Plan de sobriété & écogestes organisationnels (0 € CAPEX)* permet de valoriser pleinement les structures qui agissent fortement sur les usages (chauffage, extinction, éco-conduite, sobriété achats) sans budget de travaux.\n"
                "- **À retenir sur le test de cohérence :** l'écart entre l'objectif annoncé par la gouvernance et l'impact cumulé des actions (sobriété + investissements) permet d'identifier un éventuel sous-dimensionnement.\n"
                "- **À retenir sur la compensation :** la contribution carbone résiduelle ne se substitue pas à la réduction à la source ; un recours disproportionné déclenche une alerte bloquante."
            )

        st.subheader("Impact consolidé du plan d'actions")
        n1, n2, n3, n4 = st.columns(4)
        n1.metric("Émissions initiales (T0)", f"{ev_live['ges_t0']:.0f} t/an")
        n2.metric("Réduction nette modélisée", f"-{ev_live['ges_evites']:.1f} t/an", f"-{ev_live['red_reelle_pct']:.1f}% (SNBC : -{ev_live['cible_snbc_pct']:.1f}%)")
        n3.metric("Volume résiduel après actions", f"{ev_live['tonnes_neutralite']:.1f} t/an")
        n4.metric("Coût théorique neutralité (100 %)", f"{ev_live['cout_neutralite_ke']:.1f} k€/an", f"à {float(d['cout_compensation_eur_t']):.0f} €/t")

        st.markdown("---")
        st.subheader(f"Calculateur paramétrique d'actions ({d['profil_entite']})")
        familles = DECISIONS_PAR_PROFIL.get(d["profil_entite"], DECISIONS_PAR_PROFIL["Entreprise (PME / ETI)"])
        sel_fam = st.selectbox("Catégorie de décision :", options=familles, key=f"t2_fam_{d['id']}")

        p_nom, p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond, p_note = "", 0.0, 0.0, 0.0, 0.0, 0.0, 10.0, ""

        if sel_fam == LIBELLE_SOBRIETE_0_CAPEX:
            st.info(
                "**Module Sobriété organisationnelle (0 € CAPEX) :** calibre les gains obtenus par la discipline d'exploitation "
                "(repères ADEME : -1 °C de consigne thermique ≈ -7 % de chauffage ; extinction hors occupation ; éco-conduite ; sobriété achats)."
            )
            sb1, sb2 = st.columns(2)
            with sb1:
                deg_chauf = st.slider("Abaissement des consignes de chauffage (°C)", 0.0, 3.0, 1.5, 0.5, key=f"t2_sb_deg_{d['id']}")
                part_therm_pct = st.slider("Part du chauffage dans votre énergie totale (%)", 10, 90, 55, 5, key=f"t2_sb_pth_{d['id']}")
                vect_sob = st.selectbox("Énergie principale du chauffage", ["Gaz naturel / Fioul", "Mixte (Gaz + Électricité)", "Électricité / Réseau"], key=f"t2_sb_vec_{d['id']}")
            with sb2:
                ext_elec_pct = st.slider("Gain extinction nocturne / week-end / veilles (% sur reste énergie)", 0, 15, 7, 1, key=f"t2_sb_ext_{d['id']}")
                ecocond_pct = st.slider("Éco-conduite, limitation vitesse & sobriété déplacements (%)", 0, 15, 8, 1, key=f"t2_sb_eco_{d['id']}")
                sob_ach_pct = st.slider("Sobriété achats, mutualisation & allongement durée de vie (%)", 0, 15, 5, 1, key=f"t2_sb_ach_{d['id']}")

            en_base = max(0.0, float(d["energie_t0_mwh"]))
            ges_base = max(0.0, float(d["ges_brut_t0_t"]))

            mwh_chauf_evites = en_base * (part_therm_pct / 100.0) * (deg_chauf * 0.07)
            mwh_elec_evites = en_base * (1.0 - part_therm_pct / 100.0) * (ext_elec_pct / 100.0)
            p_mwh = round(mwh_chauf_evites + mwh_elec_evites, 1)

            fe_th = 245.0 if "Gaz naturel" in vect_sob else (150.0 if "Mixte" in vect_sob else 55.0)
            ges_en_evites = (mwh_chauf_evites * fe_th + mwh_elec_evites * 55.0) / 1000.0

            ges_mob_ref = (float(d.get("est_carburant_l", 0.0)) * float(d.get("fe_carburant_kg_l", 2.7))) / 1000.0
            if d.get("methode_saisie") != METHODES_SAISIE[2] or ges_mob_ref <= 0:
                ges_mob_ref = ges_base * 0.25
            ges_mob_evites = ges_mob_ref * (ecocond_pct / 100.0)

            ach_base_ke = float(d.get("est_achats_ke", 0.0)) if d.get("methode_saisie") == METHODES_SAISIE[2] else max(50.0, ges_base * 0.6)
            ges_ach_ref = (ach_base_ke * float(d.get("fe_achats_kg_ke", 280.0))) / 1000.0
            if d.get("methode_saisie") != METHODES_SAISIE[2]:
                ges_ach_ref = ges_base * 0.30
            ges_ach_evites = ges_ach_ref * (sob_ach_pct / 100.0)

            p_ges = round(ges_en_evites + ges_mob_evites + ges_ach_evites, 1)
            p_capex = 0.0
            p_cofin = 0.0
            eco_carb_ke = ges_mob_evites * 0.55
            eco_ach_ke = ach_base_ke * (sob_ach_pct / 100.0) * 0.25
            p_opex = round(-(eco_carb_ke + eco_ach_ke), 1)
            p_rebond = 20.0
            p_nom = f"Plan de sobriété structuré (-{deg_chauf:.1f}°C consigne, extinction -{ext_elec_pct}%, éco-conduite -{ecocond_pct}%, achats -{sob_ach_pct}%)"
            p_note = "Mesures organisationnelles à 0 € CAPEX (suivi des consignes, extinction, éco-conduite et sobriété achats ; prudence rebond 20 %)."

        elif "paramétrique m²" in sel_fam:
            pc1, pc2 = st.columns(2)
            surf = pc1.number_input("Surface concernée (m²)", min_value=10.0, value=1000.0, step=100.0, key=f"t2_surf_{d['id']}")
            chauf = pc2.selectbox("Vecteur thermique actuel", ["Gaz naturel", "Fioul", "Électricité"], key=f"t2_chauf_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({surf:.0f} m², {chauf})"
            p_capex = round(surf * 0.22, 1)
            p_cofin = round(p_capex * 0.30, 1)
            p_mwh = round(surf * 0.09, 1)
            fe_ch = 227.0 if chauf == "Gaz naturel" else (324.0 if chauf == "Fioul" else 55.0)
            p_ges = round((p_mwh * fe_ch) / 1000.0, 1)
            p_opex = -2.0
            p_rebond = 10.0
            p_note = f"Ratios paramétriques ADEME/CEE sur {surf:.0f} m² ({chauf.lower()})."

        elif "paramétrique flotte" in sel_fam:
            pc1, pc2 = st.columns(2)
            nb_veh = pc1.number_input("Nombre de véhicules concernés", min_value=1, value=5, step=1, key=f"t2_nbveh_{d['id']}")
            km_an = pc2.number_input("Kilométrage annuel moyen par véhicule (km/an)", min_value=1000, value=20000, step=2000, key=f"t2_kman_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({nb_veh} véh., {km_an} km/an)"
            p_capex = round(nb_veh * 38.0, 1)
            p_cofin = round(nb_veh * 5.0, 1)
            p_ges = round((nb_veh * km_an * 0.15) / 1000.0, 1)
            p_opex = round(-nb_veh * 1.5, 1)
            p_rebond = 15.0
            p_note = f"Renouvellement bas-carbone sur {nb_veh} véhicules ({km_an} km/an)."

        elif "paramétrique salariés" in sel_fam:
            pc1, pc2, pc3 = st.columns(3)
            nb_sal = pc1.number_input("Effectif concerné", min_value=1, value=25, step=5, key=f"t2_sal_{d['id']}")
            j_tt = pc2.slider("Jours / semaine", 1, 5, 2, key=f"t2_jtt_{d['id']}")
            dist_ar = pc3.number_input("Distance aller-retour évitée (km)", min_value=2.0, value=30.0, step=5.0, key=f"t2_dist_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} ({nb_sal} pers., {j_tt}j/sem)"
            p_capex = round(nb_sal * 0.6, 1)
            p_ges = round((nb_sal * j_tt * 45 * dist_ar * 0.18) / 1000.0, 1)
            p_opex = round(-nb_sal * 0.2, 1)
            p_mwh = round(nb_sal * j_tt * 0.3, 1)
            p_rebond = 20.0
            p_note = "Abattement d'effet rebond fixé à 20 % (report énergétique domicile et déplacements induits)."

        elif "paramétrique MWh" in sel_fam:
            pc1, pc2 = st.columns(2)
            conso_c = pc1.number_input("Consommation du périmètre ciblé (MWh/an)", min_value=10.0, value=800.0, step=50.0, key=f"t2_mwh_{d['id']}")
            gain_p = pc2.slider("Gain d'efficacité énergétique visé (%)", 5, 60, 25, key=f"t2_gp_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} (-{gain_p}% sur {conso_c:.0f} MWh)"
            p_mwh = round(conso_c * (gain_p / 100.0), 1)
            p_capex = round(p_mwh * 1.1, 1)
            p_cofin = round(p_capex * 0.25, 1)
            p_ges = round((p_mwh * 160.0) / 1000.0, 1)
            p_opex = 2.0
            p_rebond = 8.0
            p_note = "Optimisation procédés, relamping LED, récupération de chaleur ou régulation GTB."

        elif "paramétrique achats" in sel_fam:
            pc1, pc2 = st.columns(2)
            ach_k = pc1.number_input("Volume d'achats ciblé (k€/an)", min_value=10.0, value=500.0, step=50.0, key=f"t2_ack_{d['id']}")
            red_a = pc2.slider("Réduction d'intensité carbone visée (%)", 5, 60, 25, key=f"t2_ra_{d['id']}")
            p_nom = f"{sel_fam.split(' (')[0]} (-{red_a}% sur {ach_k:.0f} k€)"
            p_capex = round(ach_k * 0.08, 1)
            p_cofin = round(p_capex * 0.25, 1)
            p_ges = round((ach_k * 350.0 * (red_a / 100.0)) / 1000.0, 1)
            p_opex = round(ach_k * 0.01, 1)
            p_rebond = 10.0
            p_note = "Incorporation de matières recyclées, réemploi, éco-conception ou clauses d'achats durables."

        elif "forfait ajustable" in sel_fam:
            p_nom = sel_fam.split(" (")[0]
            p_capex, p_cofin, p_opex, p_ges, p_mwh, p_rebond = 1500.0, 600.0, 20.0, 350.0, 300.0, 15.0
            p_note = "Enveloppe territoriale indicative à consolider selon études pré-opérationnelles."

        with st.form(f"t2_form_dec_{d['id']}"):
            st.caption("Les valeurs pré-calculées ci-dessous peuvent être ajustées selon les devis ou études disponibles avant validation :")
            f_nom = st.text_input("Intitulé de l'action", value=p_nom, placeholder="Ex. Plan de sobriété thermique & éco-conduite")
            c1, c2, c3 = st.columns(3)
            f_capex = c1.number_input("CAPEX brut (k€)", min_value=0.0, value=float(p_capex), step=10.0)
            f_cofin = c1.number_input("Cofinancements / aides — CEE, ADEME, Fonds Vert (k€)", min_value=0.0, value=float(p_cofin), step=10.0)
            f_opex = c2.number_input("Variation OPEX hors énergie (k€/an, '-' = économie)", value=float(p_opex), step=2.0)
            f_rebond = c2.slider("Abattement prudentiel / effet rebond (%)", 0.0, 60.0, float(p_rebond), 5.0)
            f_ges = c3.number_input("GES évités bruts (tCO2e/an)", min_value=0.0, value=float(p_ges), step=5.0)
            f_mwh = c3.number_input("Gain énergétique brut (MWh/an)", min_value=0.0, value=float(p_mwh), step=10.0)
            f_note = st.text_input("Hypothèse technique / source", value=p_note)
            if st.form_submit_button("Ajouter l'action au plan de transition"):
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
            st.markdown("#### Portefeuille d'actions retenues")
            st.dataframe(pd.DataFrame(d["decisions_liste"]), use_container_width=True)
            bd1, bd2 = st.columns([1, 3])
            if bd1.button("Retirer la dernière action", key=f"t2_del1_{d['id']}"):
                d["decisions_liste"].pop()
                st.rerun()
            if bd2.button("Vider la liste d'actions", key=f"t2_delall_{d['id']}"):
                d["decisions_liste"] = []
                st.rerun()

        st.markdown("---")
        st.markdown("#### Cible affichée par la gouvernance & Politique de compensation")
        cur_src = str(d.get("source_objectif") or SOURCES_OBJECTIF[0])
        d["source_objectif"] = st.selectbox(
            "Support formel de l'objectif affiché :",
            options=SOURCES_OBJECTIF,
            index=SOURCES_OBJECTIF.index(cur_src) if cur_src in SOURCES_OBJECTIF else 0,
            key=f"t2_src_{d['id']}",
        )

        with st.expander("Qualification de l'ambition par questionnaire (structures sans document RSE ou plan climat formalisé)", expanded=(d["source_objectif"] == SOURCES_OBJECTIF[-1])):
            q1 = st.radio(
                "1. Niveau d'engagement exprimé par la gouvernance :",
                [
                    "Orientation générale de sobriété sans cible chiffrée",
                    "Objectif de maîtrise des charges énergétiques et carburants",
                    "Engagement structuré d'alignement sur la trajectoire nationale (SNBC)",
                ],
                index=1,
                key=f"t2_q1_{d['id']}",
            )
            q2 = st.multiselect(
                "2. Périmètres opérationnels couverts :",
                ["Énergie / chauffage / éclairage", "Flotte / déplacements", "Achats / matières / déchets", "Foncier / bâti"],
                default=["Énergie / chauffage / éclairage", "Flotte / déplacements"],
                key=f"t2_q2_{d['id']}",
            )
            q3 = st.selectbox(
                "3. Modalité de suivi en gouvernance :",
                ["Absence de suivi périodique", "Revue annuelle des consommations et factures", "Indicateurs suivis régulièrement en comité / conseil"],
                index=1,
                key=f"t2_q3_{d['id']}",
            )
            q4 = st.selectbox(
                "4. Doctrine vis-à-vis de la compensation carbone :",
                ["Aucune compensation prévue", "En appoint uniquement après réduction à la source", "Recours prioritaire dès à présent"],
                index=0,
                key=f"t2_q4_{d['id']}",
            )

            base_q = 12.0 if "Orientation" in q1 else (24.0 if "charges" in q1 else min(42.0, round(RYTHME_SNBC_ANNUEL_PCT * float(d["horizon_ans"]), 0)))
            bonus_perim = min(8.0, float(len(q2)) * 2.0)
            bonus_suivi = 0.0 if "Absence" in q3 else (3.0 if "annuelle" in q3 else 6.0)
            obj_estime_q = float(min(85.0, round(base_q + bonus_perim + bonus_suivi, 0)))

            st.write(f"**Cible équivalente qualifiée :** **-{obj_estime_q:.0f} %** à horizon {d['horizon_ans']} ans.")
            if st.button("Retenir cette estimation comme cible affichée", key=f"t2_bq_{d['id']}"):
                d["objectif_reduction_ges_pct"] = obj_estime_q
                d["source_objectif"] = "Aucune formalisation écrite (qualifié par questionnaire)"
                if "appoint" in q4:
                    d["compensation_active"] = True
                    d["part_compensee_objectif_pct"] = 10.0
                    d["qualite_compensation_ok"] = True
                elif "prioritaire" in q4:
                    d["compensation_active"] = True
                    d["part_compensee_objectif_pct"] = 40.0
                    d["qualite_compensation_ok"] = False
                d["preuves_validees"] = False
                st.rerun()

        o1, o2 = st.columns(2)
        with o1:
            d["objectif_reduction_ges_pct"] = st.slider("Objectif de réduction GES affiché (%)", 0.0, 90.0, float(d["objectif_reduction_ges_pct"]), 1.0, key=f"t2_obj_{d['id']}")
            d["cout_compensation_eur_t"] = st.number_input("Coût unitaire de référence compensation (€/tCO2e, réf. Label Bas-Carbone ~35-55 €)", min_value=0.0, value=float(d["cout_compensation_eur_t"]), step=5.0, key=f"t2_pco_{d['id']}")
            d["compensation_active"] = st.checkbox("Intégrer une enveloppe budgétaire de compensation carbone", value=bool(d["compensation_active"]), key=f"t2_ca_{d['id']}")
        with o2:
            if d["compensation_active"]:
                d["part_compensee_objectif_pct"] = st.slider("Quote-part des émissions résiduelles compensée (%)", 0.0, 100.0, float(d["part_compensee_objectif_pct"]), 1.0, key=f"t2_pcp_{d['id']}")
                d["qualite_compensation_ok"] = st.checkbox("Garanties de certification vérifiées (Label Bas-Carbone / additionnalité)", value=bool(d["qualite_compensation_ok"]), key=f"t2_qco_{d['id']}")
                if st.button("Simuler la couverture intégrale du résiduel (100 %)", key=f"t2_bneut_{d['id']}"):
                    d["part_compensee_objectif_pct"] = 100.0
                    st.rerun()

    # -------------------------------------------------------------------------
    # ONGLET 3 : NORMES & SEUILS D'ASSUJETTISSEMENT
    # -------------------------------------------------------------------------
    with t3:
        st.subheader("Contrôle de conformité réglementaire & analyse d'assujettissement")
        st.info(
            "**À retenir :** le respect des obligations légales constitue un prérequis non compensable. "
            "L'analyse ci-dessous précise l'assujettissement probable selon le gabarit et le volume énergétique du dossier ; "
            "tout statut maintenu à **'Non'** sur une exigence applicable plafonne la note finale à **59/100**."
        )

        recos_app = recommander_applicabilite_normes(d)
        if st.button("Appliquer automatiquement les statuts 'Non applicable' hors seuils réglementaires", key=f"t3_auto_{d['id']}"):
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
                st.caption(meta["seuil_clair"])
                st.info(f"**Analyse d'assujettissement du dossier :** {motif_app}")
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
                    "Écarts ou manquements identifiés :",
                    options=meta["manquements"],
                    default=[m for m in prev_m if m in meta["manquements"]],
                    key=f"t3_mq_{k_reg}_{d['id']}",
                )
                rk1, rk2, rk3 = st.columns(3)
                rk1.error(f"**Exposition juridique :** {meta['juridique']}")
                rk2.warning(f"**Impact économique :** {meta['economique']}")
                rk3.info(f"**Enjeu environnemental :** {meta['environnemental']}")
            else:
                d["reg_manquements"][k_reg] = []

        st.markdown("---")
        st.markdown("#### Matrice récapitulative des obligations légales")
        st.dataframe(pd.DataFrame(evaluer_dossier(d)["controles_reg"]), use_container_width=True)

    # -------------------------------------------------------------------------
    # ONGLET 4 : SYNTHÈSE EXÉCUTIVE, SOUTENABILITÉ, SUIVI & LIVRABLES
    # -------------------------------------------------------------------------
    with t4:
        st.subheader("1. Modalités de financement & Soutenabilité budgétaire")
        st.caption("Répartition du financement du CAPEX net (après déduction des subventions et CEE) entre fonds propres et endettement :")
        f1, f2, f3 = st.columns(3)
        d["part_emprunt_pct"] = f1.slider("Quote-part financée par emprunt (%)", 0.0, 100.0, float(d["part_emprunt_pct"]), 5.0, key=f"t4_fe_{d['id']}")
        d["duree_emprunt_ans"] = f2.number_input("Maturité de l'emprunt (années)", 1, 25, int(d["duree_emprunt_ans"]), 1, key=f"t4_fd_{d['id']}")
        d["taux_emprunt_pct"] = f3.number_input("Taux d'intérêt nominal annuel (%)", 0.0, 12.0, float(d["taux_emprunt_pct"]), 0.25, key=f"t4_ft_{d['id']}")

        with st.expander("Paramétrage des seuils d'alerte de soutenabilité financière (calibrés selon le gabarit)"):
            t_def = TAILLES_STRUCTURE[d["taille_structure"]]
            sc1, sc2, sc3 = st.columns([1.2, 1.2, 0.8])
            d["seuil_solde_annuel_ke"] = sc1.number_input(
                "Seuil d'alerte sur solde net annuel en phase d'emprunt (k€/an)",
                min_value=-1000.0,
                max_value=200.0,
                value=float(d.get("seuil_solde_annuel_ke", t_def["seuil_solde_defaut_ke"])),
                step=5.0,
                key=f"t4_ssolde_{d['id']}",
            )
            d["seuil_effort_facture_pct"] = sc2.slider(
                "Ratio maximal Annuité d'emprunt / Facture énergétique T0 (%)",
                5.0,
                120.0,
                float(d.get("seuil_effort_facture_pct", t_def["seuil_effort_facture_pct"])),
                5.0,
                key=f"t4_seff_{d['id']}",
            )
            if sc3.button("Réinitialiser gabarit", key=f"t4_sreset_{d['id']}"):
                d["seuil_solde_annuel_ke"] = float(t_def["seuil_solde_defaut_ke"])
                d["seuil_effort_facture_pct"] = float(t_def["seuil_effort_facture_pct"])
                st.rerun()

        b = evaluer_dossier(d)

        with st.expander("Suivi d'exécution pluriannuel (Réalisé N / N+1 / N+2 vs Trajectoire projetée)", expanded=bool(d.get("suivi_actif", False))):
            st.caption("Vérification ex-post des réductions d'émissions et des consommations constatées à la clôture de chaque exercice :")
            d["suivi_actif"] = st.checkbox(
                "Activer le suivi des réalisations constatées",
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
                    row_s["capex_ke"] = sc_c.number_input(f"CAPEX décaissé {row_s['Exercice']} (k€)", min_value=0.0, value=float(row_s["capex_ke"]), step=10.0, key=f"t4_sc_{j}_{d['id']}")

                b = evaluer_dossier(d)
                if b["suivi_comparatif"]:
                    st.dataframe(pd.DataFrame(b["suivi_comparatif"]), use_container_width=True)

        st.markdown("---")
        st.subheader("2. Indicateurs clés & Synthèse exécutive")

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Note normative calibrée", f"{b['score_pondere']:.1f} / 100", f"{b['ecart_seuil']:+.1f} pt vs seuil 65")
        k2.metric("Orientation d'avis", b["statut"])
        k3.metric("CAPEX net / Annuité", f"{b['capex_net']:.0f} k€", f"{b['annuite_ke']:.1f} k€/an ({b['duree_emp']} ans)")
        k4.metric("Rythme annuel vs SNBC", f"-{b['rythme_reel_annuel_pct']:.2f} %/an", f"Réf. SNBC : -{RYTHME_SNBC_ANNUEL_PCT:.1f} %/an")

        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Flux net d'exploitation", f"{b['flux_exploit_annuel_ke']:+.1f} k€/an", "Économies charges & énergie")
        s2.metric("Solde net (phase emprunt)", f"{b['solde_annuel_emprunt_ke']:+.1f} k€/an", "Exploitation moins annuité")
        s3.metric("Ratio Annuité / Facture T0", f"{b['ratio_effort_facture_pct']:.1f} %", f"Facture T0 : {b['facture_t0_ke']:.0f} k€/an")
        s4.metric("Point d'équilibre cumulé", b["annee_equilibre"], f"Solde fin : {b['solde_fin']:+.0f} k€")

        st.success("**À retenir — Synthèse exécutive du dossier :**\n\n" + b["synthese_retenir"])

        if b["plafond_legal_actif"]:
            st.error("Plafonnement réglementaire actif (59/100 max) : au moins une exigence légale applicable figure au statut 'Non' (onglet 3).")
        else:
            st.info(f"**Décomposition synthétique de la note :** {b['explication_note']}")

        with st.expander("Méthodologie de calibrage sectoriel et référentiel Étalon (90+/100)", expanded=False):
            ped1, ped2 = st.columns([1.15, 1.0])
            with ped1:
                st.markdown(f"**1. Justification de la pondération sectorielle**  \n{b['motif_calibrage']}")
                st.markdown(
                    "**2. Principes structurants du barème :**\n"
                    "- **Plancher réglementaire** : plafonnement à 59/100 en présence d'une non-conformité légale avérée.\n"
                    "- **Référentiel climatique** : évaluation indexée sur le rythme normatif **-4,2 %/an (SNBC)**.\n"
                    "- **Seuil patrimonial** : niveau critique de dette thermique calibré à **{:.0f} k€** au regard du gabarit et de la facture énergétique.".format(b["seuil_dette_proportionnel_ke"])
                )
            with ped2:
                st.markdown(f"**Référentiel Étalon ({b['sous_etalon_nom']}) :**")
                st.write(b["sous_etalon_desc"])
                df_pass = pd.DataFrame([
                    {"Composante du barème": f"Socle pondéré des 5 axes ({b['poids_resume']})", "Impact": f"{b['score_brut']:.1f}"},
                    {"Composante du barème": f"Abattement Red Flags ({len(b['red_flags'])} x -9 pt)", "Impact": f"-{b['ret_rf']:.1f}"},
                    {"Composante du barème": f"Abattement Vigilances ({len(b['vigilances'])} x -2 pt, max -12)", "Impact": f"-{b['ret_vig']:.1f}"},
                    {"Composante du barème": "Abattement pièces justificatives non validées (-6 pt)", "Impact": f"-{b['ret_prv']:.1f}"},
                    {"Composante du barème": "NOTE NORMATIVE FINALE" + (" (plafonnée)" if b["plafond_legal_actif"] else ""), "Impact": f"{b['score_pondere']:.1f} / 100"},
                ])
                st.dataframe(df_pass, use_container_width=True)

        st.markdown("---")
        st.subheader("3. Profil sur les 5 axes pondérés (T0 -> Projeté face à l'Étalon 90+)")
        st.caption("Lecture sur 100 de chaque pilier : comparaison entre l'état initial (T0), la situation projetée après actions et le niveau de référence Étalon 90+.")

        ax_left, ax_right = st.columns([1.05, 1.15])
        with ax_left:
            for ax in b["axes_5"]:
                v0 = ax["T0 (/100)"]
                vp = ax["Projeté (/100)"]
                ve = ax["Étalon 90+ (/100)"]
                st.markdown(
                    f"**{ax['Axe']}**  \n"
                    f"État T0 : `{v0:.0f}/100` → **Projeté : `{vp:.0f}/100`** ({ax['Évolution']}) • *Étalon : `{ve:.0f}/100`*"
                )
                st.progress(int(min(100, max(0, round(vp)))))
        with ax_right:
            st.dataframe(pd.DataFrame(b["axes_5"]), use_container_width=True)

        st.markdown("---")
        df_traj_idx = b["df_traj"].set_index("Période")
        g1, g2 = st.columns(2)
        with g1:
            st.subheader("Trajectoire Carbone face à la SNBC (tCO2e / an)")
            st.caption("Comparaison entre le scénario tendanciel, l'impact net des décisions, la trajectoire normative SNBC (-4,2 %/an) et la cible affichée.")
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
            st.subheader("Trajectoire Économique & Trésorerie (k€)")
            st.caption("Projection cumulée intégrant l'apport initial, le service de la dette et les économies nettes d'exploitation.")
            st.line_chart(df_traj_idx[["Trésorerie cumulée (k€)", "Économies / Coûts (k€)", "Apport + Emprunt (k€)"]])

        with st.expander("Échéancier détaillé année par année (émissions, SNBC, service de la dette et trésorerie)"):
            st.dataframe(b["df_traj"], use_container_width=True)

        st.markdown("---")
        st.subheader("4. Conditions cumulatives de validation, Red Flags & Vigilances")
        c_col1, c_col2 = st.columns(2)
        with c_col1:
            for c in b["conditions_liste"]:
                st.markdown(f"- {'✅' if c['validee'] else '❌'} **{c['libelle']}** — {c['detail']}")
        with c_col2:
            if b["red_flags"]:
                for rf in b["red_flags"]:
                    st.error(f"Red Flag : {rf}")
            else:
                st.success("Aucun Red Flag bloquant identifié.")
            for vg in b["vigilances"]:
                st.warning(f"Point de vigilance : {vg}")

        st.markdown("---")
        st.subheader("5. Conclusions modifiables & Livrables")
        st.caption("Synthèses pré-rédigées à partir des données du dossier, ajustables avant édition des documents de comité.")

        if not str(d.get("diagnostic_editable") or "").strip():
            d["diagnostic_editable"] = b["diag_defaut"]
        if st.button("Actualiser le diagnostic", key=f"t4_rg_d_{d['id']}"):
            d["diagnostic_editable"] = b["diag_defaut"]
            st.rerun()
        d["diagnostic_editable"] = st.text_area("1. Diagnostic technique & financier", value=str(d["diagnostic_editable"]), height=140, key=f"t4_ta_d_{d['id']}")

        if not str(d.get("recommandations_editables") or "").strip():
            d["recommandations_editables"] = b["recos_defaut"]
        if st.button("Actualiser les recommandations & dispositifs financiers", key=f"t4_rg_r_{d['id']}"):
            d["recommandations_editables"] = b["recos_defaut"]
            st.rerun()
        d["recommandations_editables"] = st.text_area("2. Recommandations & leviers de financement", value=str(d["recommandations_editables"]), height=115, key=f"t4_ta_r_{d['id']}")

        b_fin = evaluer_dossier(d)
        if not str(d.get("avis_editable") or "").strip():
            d["avis_editable"] = b_fin["avis_defaut"]
        if st.button("Actualiser l'avis expert complet", key=f"t4_rg_a_{d['id']}"):
            d["avis_editable"] = b_fin["avis_defaut"]
            st.rerun()
        d["avis_editable"] = st.text_area("3. Avis expert en amont du comité", value=str(d["avis_editable"]), height=200, key=f"t4_ta_a_{d['id']}")

        b_exp = evaluer_dossier(d)
        slug = d["nom_cible"].lower().replace(" ", "_")
        ex1, ex2, ex3, ex4 = st.columns(4)
        ex1.download_button("Télécharger l'avis (.md)", data=b_exp["avis_retenu"].encode("utf-8"), file_name=f"avis_{slug}.md", mime="text/markdown")
        ex2.download_button("Exporter Excel (.xlsx)", data=build_excel_export(d, b_exp), file_name=f"archetype_vert_{slug}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        ex3.download_button("Rapport TBI-RU (.html)", data=build_tbi_ru_html(d, b_exp).encode("utf-8"), file_name=f"TBI_RU_{slug}.html", mime="text/html")
        if ex4.button("Sauvegarder dans Supabase", key=f"t4_sb_{d['id']}"):
            if save_vert_to_supabase(sb_client, user_email, d):
                st.success(f"Dossier « {d['nom_cible']} » enregistré pour {user_email}.")
            else:
                st.warning("Sauvegarde Supabase indisponible : conservé en session locale.")
