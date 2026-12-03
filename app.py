import html
import io
import math
import os
from datetime import date, datetime
from typing import Any, Dict, List, Optional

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
    "(Collectivités, Entreprises & ESS) • Avis expert en amont du comité."
)
SEUIL_POSITIF = 65.0

PROFILS_ENTITE: Dict[str, Dict[str, Any]] = {
    "Collectivité territoriale": {
        "code_naf_type": "84.11Z (EPCI / Commune)",
        "leviers_fin": "Fonds Vert, ADEME, CEE, Prêts/dispositifs verts Banque des Territoires, Pacte fiscal / 14CE",
        "cadre_type": "SPASER / 14CE, ZAN, Décret tertiaire (OPERAT), Décret BACS, Taxonomie / DNSH",
    },
    "Entreprise (PME / ETI)": {
        "code_naf_type": "25.11Z / 62.02A / 16.23Z",
        "leviers_fin": "CEE, Aides ADEME / Régions, Prêts verts Bpifrance / bancaires, éco-bonifications",
        "cadre_type": "Taxonomie UE / DNSH, CSRD / ESRS simplifiée, Décret tertiaire, Audit/SME énergie, BACS",
    },
    "Structure ESS": {
        "code_naf_type": "88.99B / 85.42Z / 68.20B",
        "leviers_fin": "Fonds Vert / ADEME, CEE, Quasi-fonds propres à impact / CDC, mécénat & aides territoriales",
        "cadre_type": "Critères ESUS, ODD prioritaires, Taxonomie / DNSH, Décret tertiaire & sobriété bâti",
    },
}

DECISIONS_TYPES: Dict[str, Dict[str, Any]] = {
    "Bâti, ouvertures & isolation (fenêtres, combles, réhabilitation)": {
        "capex_brut_ke": 420.0,
        "cofinancements_verts_ke": 150.0,
        "opex_annuel_var_ke": -38.0,
        "ges_evites_projet_t": 95.0,
        "gain_energie_mwh": 280.0,
        "effet_rebond_pct": 10.0,
        "vigilance": "Vérifier la ventilation/qualité d'air, la réduction réelle de la dette thermique et le temps de retour.",
    },
    "Équipements énergétiques & régulation (PAC, LED, BACS, solaire)": {
        "capex_brut_ke": 310.0,
        "cofinancements_verts_ke": 110.0,
        "opex_annuel_var_ke": -46.0,
        "ges_evites_projet_t": 120.0,
        "gain_energie_mwh": 340.0,
        "effet_rebond_pct": 8.0,
        "vigilance": "Vérifier l'entretien/maintenance des équipements et l'adéquation aux besoins réels.",
    },
    "Flotte de véhicules & mobilité (parc, électrification, piste cyclable, transport)": {
        "capex_brut_ke": 650.0,
        "cofinancements_verts_ke": 180.0,
        "opex_annuel_var_ke": -25.0,
        "ges_evites_projet_t": 160.0,
        "gain_energie_mwh": 220.0,
        "effet_rebond_pct": 15.0,
        "vigilance": "Surveiller l'empreinte de fabrication/chantier, le kilométrage ou le report modal effectif et les charges fixes.",
    },
    "Télétravail & organisation / surfaces (TT, réorganisation sites)": {
        "capex_brut_ke": 45.0,
        "cofinancements_verts_ke": 0.0,
        "opex_annuel_var_ke": -18.0,
        "ges_evites_projet_t": 55.0,
        "gain_energie_mwh": 75.0,
        "effet_rebond_pct": 20.0,
        "vigilance": "Attention aux effets rebond (domicile, numérique) et au maintien des charges fixes si les surfaces ne sont pas adaptées.",
    },
    "Matières, achats & économie circulaire (biosourcés, réemploi, déchets)": {
        "capex_brut_ke": 180.0,
        "cofinancements_verts_ke": 65.0,
        "opex_annuel_var_ke": -12.0,
        "ges_evites_projet_t": 85.0,
        "gain_energie_mwh": 90.0,
        "effet_rebond_pct": 10.0,
        "vigilance": "Vérifier la disponibilité locale des filières/matières et l'équilibre des coûts d'achat ou de tri.",
    },
    "Foncier & infrastructures territoriales (ZAN, friches, aménagements)": {
        "capex_brut_ke": 2500.0,
        "cofinancements_verts_ke": 950.0,
        "opex_annuel_var_ke": 60.0,
        "ges_evites_projet_t": 340.0,
        "gain_energie_mwh": 450.0,
        "effet_rebond_pct": 15.0,
        "vigilance": "Vigilance sur l'emprise foncière, l'empreinte initiale des travaux, l'OPEX d'entretien et l'horizon de retour.",
    },
    "Autre décision (saisie libre)": {
        "capex_brut_ke": 0.0,
        "cofinancements_verts_ke": 0.0,
        "opex_annuel_var_ke": 0.0,
        "ges_evites_projet_t": 0.0,
        "gain_energie_mwh": 0.0,
        "effet_rebond_pct": 0.0,
        "vigilance": "Saisissez librement l'intitulé et vos propres données chiffrées pour modéliser toute décision hors catalogue.",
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


def default_dossiers_vert() -> List[Dict[str, Any]]:
    return [
        {
            "id": "vert-pme-sans-bilan",
            "nom_cible": "SAS Armor Matériaux & Énergie",
            "profil_entite": "Entreprise (PME / ETI)",
            "code_postal": "22000",
            "code_naf": "25.11Z",
            "contexte_projet": "Audit d'une PME sans bilan GES préalable : estimation à partir des factures d'énergie, carburants et achats, puis test de décisions (isolation/ouvertures, télétravail ou saisie libre).",
            "activer_retrospectif": True,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 680.0,
            "ges_retro_n1_t": 635.0,
            "conso_retro_n3_mwh": 1480.0,
            "conso_retro_n1_mwh": 1390.0,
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
            "horizon_ans": 5,
            "decisions_liste": [
                {
                    "nom": "Isolation & changement des ouvertures atelier",
                    "type_decision": "Bâti, ouvertures & isolation (fenêtres, combles, réhabilitation)",
                    "capex_brut_ke": 240.0,
                    "cofinancements_verts_ke": 80.0,
                    "opex_annuel_var_ke": -22.0,
                    "ges_evites_projet_t": 95.0,
                    "gain_energie_mwh": 165.0,
                    "effet_rebond_pct": 10.0,
                    "note": "Remplacement menuiseries vétustes et isolation toiture.",
                },
                {
                    "nom": "Télétravail 2j/semaine (fonctions support)",
                    "type_decision": "Télétravail & organisation / surfaces (TT, réorganisation sites)",
                    "capex_brut_ke": 15.0,
                    "cofinancements_verts_ke": 0.0,
                    "opex_annuel_var_ke": -8.0,
                    "ges_evites_projet_t": 32.0,
                    "gain_energie_mwh": 25.0,
                    "effet_rebond_pct": 20.0,
                    "note": "Réduction trajets domicile-travail avec prise en compte d'un effet rebond.",
                },
            ],
            "objectif_reduction_ges_pct": 25.0,
            "compensation_active": False,
            "part_compensee_objectif_pct": 0.0,
            "cout_compensation_eur_t": 45.0,
            "qualite_compensation_ok": True,
            "reg_decret_tertiaire": "Partiel",
            "reg_audit_sme_energie": "Partiel",
            "reg_decret_bacs": "Non applicable",
            "reg_taxonomie_dnsh": "Partiel",
            "reg_cadre_specifique": "Partiel",
            "nb_red_flags_manuels": 0,
            "nb_vigilances_manuelles": 1,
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
            "contexte_projet": "Arbitrage d'investissement public et trajectoire territoriale (ex. piste cyclable, métro ou projet saisi librement).",
            "activer_retrospectif": True,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 14200.0,
            "ges_retro_n1_t": 13550.0,
            "conso_retro_n3_mwh": 28500.0,
            "conso_retro_n1_mwh": 26800.0,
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
            "decisions_liste": [
                {
                    "nom": "Réseau structurant de pistes cyclables",
                    "type_decision": "Flotte de véhicules & mobilité (parc, électrification, piste cyclable, transport)",
                    "capex_brut_ke": 4800.0,
                    "cofinancements_verts_ke": 1900.0,
                    "opex_annuel_var_ke": 45.0,
                    "ges_evites_projet_t": 2100.0,
                    "gain_energie_mwh": 1150.0,
                    "effet_rebond_pct": 15.0,
                    "note": "Report modal progressif sur trajets courts et moyens.",
                }
            ],
            "objectif_reduction_ges_pct": 30.0,
            "compensation_active": True,
            "part_compensee_objectif_pct": 10.0,
            "cout_compensation_eur_t": 45.0,
            "qualite_compensation_ok": True,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Oui",
            "reg_decret_bacs": "Partiel",
            "reg_taxonomie_dnsh": "Oui",
            "reg_cadre_specifique": "Oui",
            "nb_red_flags_manuels": 0,
            "nb_vigilances_manuelles": 1,
            "diagnostic_editable": "",
            "recommandations_editables": "",
            "avis_editable": "",
        },
        {
            "id": "vert-ess-diagnostic",
            "nom_cible": "SCIC Tiers-Lieu & Réemploi Solidaire",
            "profil_entite": "Structure ESS",
            "code_postal": "44000",
            "code_naf": "68.20B",
            "contexte_projet": "Diagnostic à date et suivi des objectifs pour un tiers-lieu en cours de structuration.",
            "activer_retrospectif": False,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 480.0,
            "ges_retro_n1_t": 440.0,
            "conso_retro_n3_mwh": 920.0,
            "conso_retro_n1_mwh": 870.0,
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
                if "decisions_liste" not in p or not isinstance(p["decisions_liste"], list):
                    p["decisions_liste"] = []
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


def render_bandeau_bleu(dossier: Dict[str, Any], bilan: Optional[Dict[str, Any]] = None) -> None:
    nom = html.escape(str(dossier.get("nom_cible", "Dossier")))
    profil = html.escape(str(dossier.get("profil_entite", "Collectivité territoriale")))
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
        f'color: #bfdbfe;">{html.escape(NOM_SOLUTION)} • TRAJECTOIRE, DÉCISIONS, NORMES &amp; COMPENSATION</div>'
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

    ges_cumules_evites = cons["ges_evites_net"] * horizon
    cout_abattement_eur_t = round((cons["capex_net"] * 1000.0) / ges_cumules_evites, 0) if ges_cumules_evites > 0 and cons["capex_net"] > 0 else 0.0

    obj_red_pct = float(dossier.get("objectif_reduction_ges_pct", 30.0))
    ges_cible_horizon_t = round(max(0.0, ges_t0 * (1.0 - obj_red_pct / 100.0)), 1)
    ges_projete_apres_reduction_t = round(max(0.0, ges_t0 - cons["ges_evites_net"]), 1)
    reduction_reelle_pct = round((cons["ges_evites_net"] / ges_t0) * 100.0, 1) if ges_t0 > 0 else 0.0

    comp_active = bool(dossier.get("compensation_active", False))
    part_comp_pct = float(dossier.get("part_compensee_objectif_pct", 0.0)) if comp_active else 0.0
    cout_comp_t = max(0.0, float(dossier.get("cout_compensation_eur_t", 45.0)))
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
        "ges_evites_brut": cons["ges_evites_brut"],
        "ges_evites": cons["ges_evites_net"],
        "gain_mwh": cons["gain_energie_mwh"],
        "gain_energie_opex_ke": gain_energie_opex_ke,
        "opex_total_var_ke": opex_total_var_ke,
        "retour_financier_ans": retour_financier_ans,
        "cout_abattement_eur_t": cout_abattement_eur_t,
        "obj_red_pct": obj_red_pct,
        "ges_cible_horizon_t": ges_cible_horizon_t,
        "ges_projete_apres_reduction_t": ges_projete_apres_reduction_t,
        "reduction_reelle_pct": reduction_reelle_pct,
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

    if bool(dossier.get("activer_retrospectif", True)):
        ges_n3 = max(0.0, float(dossier.get("ges_retro_n3_t", ges_t0)))
        ges_n1 = max(0.0, float(dossier.get("ges_retro_n1_t", ges_t0)))
        ges_n2 = round((ges_n3 + ges_n1) / 2.0, 1)
        for label, val in [("N-3", ges_n3), ("N-2", ges_n2), ("N-1", ges_n1)]:
            rows.append({
                "Période": label,
                "Phase": "Rétrospectif",
                "GES Tendanciel / Historique (tCO2e)": round(val, 1),
                "GES avec décisions (tCO2e)": round(val, 1),
                "GES résiduel après comp. (tCO2e)": round(val, 1),
                "Objectif cible (tCO2e)": None,
                "CAPEX net (k€)": 0.0,
                "Var. OPEX + Comp. (k€)": 0.0,
                "Solde financier cumulé (k€)": 0.0,
            })

    rows.append({
        "Période": "T0",
        "Phase": "État des lieux",
        "GES Tendanciel / Historique (tCO2e)": round(ges_t0, 1),
        "GES avec décisions (tCO2e)": round(ges_t0, 1),
        "GES résiduel après comp. (tCO2e)": round(ges_t0, 1),
        "Objectif cible (tCO2e)": round(ges_t0, 1),
        "CAPEX net (k€)": 0.0,
        "Var. OPEX + Comp. (k€)": 0.0,
        "Solde financier cumulé (k€)": 0.0,
    })

    if bool(dossier.get("activer_projection", True)):
        solde_cumule = 0.0
        ramp_years = min(2, horizon)
        for y in range(1, horizon + 1):
            frac_dec = min(1.0, y / float(ramp_years)) if calc["nb_decisions"] > 0 else 0.0
            ges_dec = round(max(0.0, ges_t0 - calc["ges_evites"] * frac_dec), 1)
            comp_y = round(ges_dec * (calc["part_comp_pct"] / 100.0), 1) if calc["comp_active"] else 0.0
            ges_res = round(max(0.0, ges_dec - comp_y), 1)
            obj_y = round(ges_t0 - (ges_t0 - calc["ges_cible_horizon_t"]) * (y / float(horizon)), 1)

            capex_y = calc["capex_net_ke"] if y == 1 else 0.0
            cout_comp_y = round((comp_y * float(dossier.get("cout_compensation_eur_t", 45.0))) / 1000.0, 1) if calc["comp_active"] else 0.0
            opex_y = round(calc["opex_total_var_ke"] * frac_dec + cout_comp_y, 1)
            # Solde cumulé : positif = gain financier net cumulé, négatif = effort financier net cumulé
            solde_cumule = round(solde_cumule - capex_y - opex_y, 1)

            rows.append({
                "Période": f"T+{y}",
                "Phase": "Projection",
                "GES Tendanciel / Historique (tCO2e)": round(ges_t0, 1),
                "GES avec décisions (tCO2e)": ges_dec,
                "GES résiduel après comp. (tCO2e)": ges_res,
                "Objectif cible (tCO2e)": obj_y,
                "CAPEX net (k€)": capex_y,
                "Var. OPEX + Comp. (k€)": opex_y,
                "Solde financier cumulé (k€)": solde_cumule,
            })

    return pd.DataFrame(rows)


def render_trajectoire_chart(df_traj: pd.DataFrame, comp_active: bool) -> None:
    if go is not None:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=df_traj["Période"],
            y=df_traj["GES Tendanciel / Historique (tCO2e)"],
            mode="lines+markers",
            name="Historique / Tendanciel (sans action)",
            line=dict(color="#94a3b8", dash="dot", width=2),
        ))
        fig.add_trace(go.Scatter(
            x=df_traj["Période"],
            y=df_traj["GES avec décisions (tCO2e)"],
            mode="lines+markers",
            name="Trajectoire avec décisions",
            line=dict(color="#1d4ed8", width=3),
        ))
        if comp_active:
            fig.add_trace(go.Scatter(
                x=df_traj["Période"],
                y=df_traj["GES résiduel après comp. (tCO2e)"],
                mode="lines+markers",
                name="Résiduel après compensation",
                line=dict(color="#059669", dash="dashdot", width=2.2),
            ))
        fig.add_trace(go.Scatter(
            x=df_traj["Période"],
            y=df_traj["Objectif cible (tCO2e)"],
            mode="lines",
            name="Trajectoire Objectif cible",
            line=dict(color="#d97706", dash="dash", width=2),
        ))
        fig.update_layout(
            yaxis_title="Émissions (tCO2e / an)",
            xaxis_title="Horizon temporel",
            height=370,
            margin=dict(l=40, r=20, t=25, b=40),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.line_chart(df_traj.set_index("Période")[["GES Tendanciel / Historique (tCO2e)", "GES avec décisions (tCO2e)"]])


def evaluer_vert_complet(dossier: Dict[str, Any]) -> Dict[str, Any]:
    calc = calculer_vert(dossier)
    red_flags_auto: List[str] = []
    vigilances_auto: List[str] = []
    controles_reg: List[Dict[str, str]] = []

    reg_items = [
        ("Décret Tertiaire (bâtiments ≥ 1 000 m² / OPERAT)", str(dossier.get("reg_decret_tertiaire", "Partiel"))),
        ("Audit énergétique réglementaire / SME (ISO 50001)", str(dossier.get("reg_audit_sme_energie", "Partiel"))),
        ("Décret BACS (pilotage / régulation CVC)", str(dossier.get("reg_decret_bacs", "Partiel"))),
        ("Taxonomie européenne & critère DNSH", str(dossier.get("reg_taxonomie_dnsh", "Partiel"))),
        ("Cadre profil (SPASER/14CE, CSRD/ESRS ou ESUS/ODD)", str(dossier.get("reg_cadre_specifique", "Partiel"))),
    ]

    for lib, etat in reg_items:
        if etat == "Non":
            statut = "🚩 Non conforme"
            red_flags_auto.append(f"Non-conformité réglementaire : {lib}.")
            action = "Plan de mise en conformité immédiat requis."
        elif etat == "Partiel":
            statut = "⚠️ En cours / Partiel"
            vigilances_auto.append(f"Conformité partielle : {lib}.")
            action = "Sécuriser le calendrier et les justificatifs."
        elif etat == "Oui":
            statut = "✅ Conforme / Maîtrisé"
            action = "Maintien de la veille et des preuves."
        else:
            statut = "ℹ️ Non applicable"
            action = "Vérification périodique des seuils."
        controles_reg.append({
            "Exigence réglementaire / référentiel": lib,
            "État constaté": etat,
            "Statut": statut,
            "Action requise": action,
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

    # 5 axes réels : Situation actuelle (T0) vs Situation projetée (avec décisions)
    nb_non_conf = sum(1 for _, e in reg_items if e == "Non")
    nb_part = sum(1 for _, e in reg_items if e == "Partiel")

    # Axe 1 : Carbone & Trajectoire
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

    # Axe 2 : Énergie & Bâti
    axe_energie_t0 = max(25.0, min(85.0, 58.0 + part_verte * 0.25 - (12.0 if dette_th > 1500.0 else (6.0 if dette_th > 600.0 else 0.0))))
    gain_e_pct = (calc["gain_mwh"] / calc["energie_t0"] * 100.0) if calc["energie_t0"] > 0 else 0.0
    axe_energie_proj = max(25.0, min(95.0, axe_energie_t0 + gain_e_pct * 0.85))

    # Axe 3 : Ressources & Déchets
    axe_ress_t0 = max(
        25.0,
        min(90.0, 0.5 * float(dossier.get("taux_valorisation_dechets_pct", 50.0)) + 0.35 * float(dossier.get("sobriete_fonciere_pct", 60.0)) + 10.0),
    )
    bonus_ress = 8.0 if any("circulaire" in str(d.get("type_decision", "")).lower() or "foncier" in str(d.get("type_decision", "")).lower() for d in dossier.get("decisions_liste", [])) else 0.0
    axe_ress_proj = min(95.0, axe_ress_t0 + bonus_ress)

    # Axe 4 : Conformité normes
    axe_normes_t0 = max(20.0, 90.0 - nb_non_conf * 20.0 - nb_part * 8.0)
    axe_normes_proj = min(95.0, axe_normes_t0 + (6.0 if calc["nb_decisions"] > 0 and nb_non_conf == 0 else 0.0))

    # Axe 5 : Preuves & Fiabilité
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

    profil = dossier.get("profil_entite", "Collectivité territoriale")
    profil_info = PROFILS_ENTITE.get(profil, list(PROFILS_ENTITE.values())[0])
    comp_resume = (
        f"Compensation active ({calc['part_comp_pct']:.0f} % -> {calc['tonnes_compensees_t']:.1f} t/an, "
        f"coût annuel {calc['cout_annuel_comp_ke']:.1f} k€/an, résiduel final {calc['ges_residuel_final_t']:.1f} t/an)."
        if calc["comp_active"]
        else "Aucune compensation activée (pilotage centré sur la réduction directe à la source)."
    )

    diag_defaut = (
        f"- Profil : {profil} (NAF {dossier.get('code_naf', '')}).\n"
        f"- Historique & Situation à date (T0) : évolution rétrospective GES de {calc['var_ges_retro_pct']:+.1f} %, "
        f"émissions brutes T0 de {calc['ges_t0']:.0f} tCO2e/an et consommation énergétique de {calc['energie_t0']:.0f} MWh/an "
        f"(facture estimée à {calc['facture_energie_t0_ke']:.0f} k€/an) ; dette thermique estimée à {dette_th:.0f} k€.\n"
        f"- Projection ({calc['horizon']} ans, {calc['nb_decisions']} décision(s) active(s)) : CAPEX brut {calc['capex_brut']:.0f} k€, "
        f"cofinancements verts {calc['cofin_verts']:.0f} k€ (CAPEX net {calc['capex_net_ke']:.0f} k€), "
        f"GES évités nets {calc['ges_evites']:.0f} tCO2e/an ({calc['reduction_reelle_pct']:.1f} % vs objectif {calc['obj_red_pct']:.0f} %), "
        f"variation nette OPEX {calc['opex_total_var_ke']:+.1f} k€/an.\n"
        f"- Compensation : {comp_resume}"
    )

    recos_defaut = (
        f"- [Réduction avant compensation] Prioriser la sobriété et l'efficacité énergétique/opérationnelle avant toute compensation "
        f"| À court terme si non suivi : exposition aux hausses d'énergie/fluides et critiques de crédibilité "
        f"| Pour l'avis expert : condition de solidité de la trajectoire.\n"
        f"- [Leviers & cofinancements] Mobiliser {profil_info['leviers_fin']} "
        f"| À court terme si non suivi : reste à charge CAPEX plus élevé "
        f"| Pour l'avis expert : amélioration du ratio coût/impact.\n"
        f"- [Conformité & preuves] Consolider les pièces justificatives et le suivi réglementaire ({profil_info['cadre_type']}) "
        f"| À court terme si non suivi : risque de non-conformité ou de décote probatoire "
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
            height=390,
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
        "CAPEX net (k€)": calc["capex_net_ke"],
        "Variation nette OPEX (k€/an)": calc["opex_total_var_ke"],
        "Compensation active": "Oui" if calc["comp_active"] else "Non",
        "Tonnes compensées (t/an)": calc["tonnes_compensees_t"],
        "Coût annuel compensation (k€/an)": calc["cout_annuel_comp_ke"],
    }])
    df_dec = pd.DataFrame(dossier.get("decisions_liste", [])) if dossier.get("decisions_liste") else pd.DataFrame([{"Décision": "Aucune décision enregistrée"}])
    df_avis = pd.DataFrame([{
        "Diagnostic": bilan["diag_retenu"],
        "Recommandations": bilan["recos_retenues"],
        "Avis expert complet": bilan["avis_retenu"],
    }])

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_synth.to_excel(writer, sheet_name="Synthese_Vert", index=False)
        bilan["trajectoire_df"].to_excel(writer, sheet_name="Trajectoire_Annuelle", index=False)
        df_dec.to_excel(writer, sheet_name="Decisions", index=False)
        df_avis.to_excel(writer, sheet_name="Avis_Expert", index=False)
    output.seek(0)
    return output.getvalue()


def build_tbi_ru_vert_html(dossier: Dict[str, Any], bilan: Dict[str, Any]) -> str:
    calc = bilan["calc"]
    nom = html.escape(str(dossier["nom_cible"]))
    profil = html.escape(str(dossier["profil_entite"]))
    rows_reg = "".join(
        f"<tr><td><strong>{html.escape(r['Exigence réglementaire / référentiel'])}</strong></td>"
        f"<td>{html.escape(r['État constaté'])}</td>"
        f"<td>{html.escape(r['Statut'])}</td>"
        f"<td>{html.escape(r['Action requise'])}</td></tr>"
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
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; margin: 0; padding: 20px; font-size: 11.5px; line-height: 1.42; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; gap: 16px; background: linear-gradient(120deg, #0f294a 0%, #1d4ed8 58%, #2563eb 100%); color: #fff; border-radius: 10px; padding: 15px 18px; margin-bottom: 14px; }}
  .brand {{ font-size: 10px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #bfdbfe; }}
  h1 {{ margin: 4px 0; font-size: 19px; color: #fff; }}
  .badge {{ background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.35); border-radius: 8px; padding: 9px 14px; text-align: right; min-width: 165px; }}
  .score-big {{ font-size: 22px; font-weight: 800; }}
  .note-expl {{ font-size: 10.5px; background: #f1f5f9; padding: 7px 10px; border-radius: 6px; margin-bottom: 12px; color: #334155; }}
  .grid-2 {{ display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 14px; margin-bottom: 14px; }}
  .box {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 12px; background: #f8fafc; margin-bottom: 12px; }}
  .box h2 {{ margin: 0 0 7px 0; font-size: 12px; text-transform: uppercase; color: #1e3a8a; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 11px; background: #fff; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px 7px; text-align: left; vertical-align: top; }}
  th {{ background: #e2e8f0; font-size: 10.5px; text-transform: uppercase; }}
  .footer {{ margin-top: 14px; padding-top: 8px; border-top: 1px solid #e2e8f0; font-size: 10px; color: #64748b; display: flex; justify-content: space-between; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <div class="brand">{html.escape(NOM_SOLUTION)} • TBI-RU TRAJECTOIRE, DÉCISIONS, NORMES &amp; COMPENSATION</div>
      <h1>{nom} <span style="font-weight:400; color:#dbeafe;">({profil})</span></h1>
      <div style="color:#dbeafe;">GES évités nets : <strong>{calc['ges_evites']:.0f} t/an</strong> • CAPEX net : <strong>{calc['capex_net_ke']:.0f} k€</strong> • Variation OPEX : <strong>{calc['opex_total_var_ke']:+.1f} k€/an</strong> • Résiduel : <strong>{calc['ges_residuel_final_t']:.1f} t/an</strong></div>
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
    <h2>Contrôle de conformité réglementaire &amp; référentiels</h2>
    <table>
      <thead><tr><th>Exigence / Référentiel</th><th>État</th><th>Statut</th><th>Action requise</th></tr></thead>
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
                    "contexte_projet": "",
                    "activer_retrospectif": True,
                    "activer_etat_lieux": True,
                    "activer_projection": True,
                    "ges_retro_n3_t": 1200.0,
                    "ges_retro_n1_t": 1120.0,
                    "conso_retro_n3_mwh": 2400.0,
                    "conso_retro_n1_mwh": 2250.0,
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
            "CAPEX net (k€)": c["capex_net_ke"],
            "Red Flags": b["nb_rf_total"],
            "Note pondérée (/100)": b["score_pondere"],
            "Avis expert": b["statut"],
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True)


def render_audit_vert(dossier: Dict[str, Any]) -> None:
    bilan_init = evaluer_vert_complet(dossier)
    render_bandeau_bleu(dossier, bilan_init)

    t1, t2, t3, t4 = st.tabs([
        "1. Horizons & Estimation GES",
        "2. Décisions, Objectifs & Compensation",
        "3. Normes & Réglementation",
        "4. Trajectoire, Synthèse & Avis Expert",
    ])

    with t1:
        st.subheader("Horizons temporels (ensemble ou séparément) & estimation GES")
        p_col1, p_col2, p_col3 = st.columns([1.4, 0.8, 0.8])
        with p_col1:
            profils = list(PROFILS_ENTITE.keys())
            idx_p = profils.index(dossier["profil_entite"]) if dossier["profil_entite"] in profils else 0
            dossier["profil_entite"] = st.selectbox("Profil d'entité", options=profils, index=idx_p, key=f"prof_{dossier['id']}")
        with p_col2:
            dossier["code_naf"] = st.text_input("Code NAF / Type", value=str(dossier["code_naf"]), key=f"vnaf_{dossier['id']}")
        with p_col3:
            dossier["preuves_validees"] = st.checkbox("Preuves / bilans validés", value=bool(dossier["preuves_validees"]), key=f"vprv_{dossier['id']}")

        m_col1, m_col2, m_col3 = st.columns(3)
        with m_col1:
            dossier["activer_retrospectif"] = st.checkbox("1. Rétrospectif (N-3 → N-1)", value=bool(dossier["activer_retrospectif"]), key=f"act_r_{dossier['id']}")
            if dossier["activer_retrospectif"]:
                dossier["ges_retro_n3_t"] = st.number_input("GES historiques N-3 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_retro_n3_t"]), step=20.0, key=f"gn3_{dossier['id']}")
                dossier["ges_retro_n1_t"] = st.number_input("GES historiques N-1 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_retro_n1_t"]), step=20.0, key=f"gn1_{dossier['id']}")
        with m_col2:
            dossier["activer_etat_lieux"] = st.checkbox("2. État des lieux à date (T0)", value=bool(dossier["activer_etat_lieux"]), key=f"act_e_{dossier['id']}")
            if dossier["activer_etat_lieux"]:
                dossier["ges_brut_t0_t"] = st.number_input("GES bruts retenus à date T0 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_brut_t0_t"]), step=20.0, key=f"gt0_{dossier['id']}")
                dossier["energie_t0_mwh"] = st.number_input("Consommation énergie T0 (MWh/an)", min_value=0.0, value=float(dossier["energie_t0_mwh"]), step=50.0, key=f"et0_{dossier['id']}")
                dossier["prix_energie_eur_mwh"] = st.number_input("Coût moyen énergie (€/MWh)", min_value=0.0, value=float(dossier["prix_energie_eur_mwh"]), step=5.0, key=f"pe_{dossier['id']}")
                dossier["dette_thermique_ke"] = st.number_input("Dette thermique / bâti à rénover (k€)", min_value=0.0, value=float(dossier["dette_thermique_ke"]), step=50.0, key=f"dt_{dossier['id']}")
        with m_col3:
            dossier["activer_projection"] = st.checkbox("3. Projection sur la durée", value=bool(dossier["activer_projection"]), key=f"act_p_{dossier['id']}")
            if dossier["activer_projection"]:
                dossier["horizon_ans"] = st.number_input("Horizon de projection (années)", 1, 20, int(dossier["horizon_ans"]), 1, key=f"hor_{dossier['id']}")
                dossier["part_verte_depenses_pct"] = st.slider("Part verte des dépenses / investissements (%)", 0.0, 100.0, float(dossier["part_verte_depenses_pct"]), 1.0, key=f"pv_pct_{dossier['id']}")
                dossier["taux_valorisation_dechets_pct"] = st.slider("Valorisation déchets / circularité (%)", 0.0, 100.0, float(dossier["taux_valorisation_dechets_pct"]), 1.0, key=f"dec_{dossier['id']}")
                dossier["sobriete_fonciere_pct"] = st.slider("Sobriété foncière / réemploi bâti (%)", 0.0, 100.0, float(dossier["sobriete_fonciere_pct"]), 1.0, key=f"sob_{dossier['id']}")

        with st.expander("🧮 Pas de bilan GES ? Estimer à partir des factures / données d'activité", expanded=not bool(dossier["preuves_validees"])):
            st.caption("Ordres de grandeur pré-remplis (ajustables si vous disposez de facteurs plus fins issus de la Base Empreinte® ADEME).")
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

            ges_est = estimer_ges_activite(dossier)
            energie_est = round(float(dossier["est_elec_mwh"]) + float(dossier["est_gaz_mwh"]), 1)
            st.write(f"**Estimation issue des données d'activité :** **{ges_est:.1f} tCO2e/an** (et **{energie_est:.0f} MWh/an** d'énergie).")
            if st.button("Injecter cette estimation dans l'état des lieux T0", key=f"inj_ges_{dossier['id']}"):
                dossier["ges_brut_t0_t"] = ges_est
                if energie_est > 0:
                    dossier["energie_t0_mwh"] = energie_est
                st.rerun()

    with t2:
        st.subheader("Décisions (catalogue pré-rempli ou saisie libre), objectifs & compensation")
        types_list = list(DECISIONS_TYPES.keys())
        sel_type = st.selectbox("Choisir une décision type (ordres de grandeur modifiables) ou « Autre décision (saisie libre) »", options=types_list, key=f"sel_dt_{dossier['id']}")
        preset = DECISIONS_TYPES[sel_type]
        st.caption(f"**Repère / vigilance :** {preset['vigilance']}")

        with st.form(f"add_dec_form_{dossier['id']}"):
            default_label = "" if sel_type == "Autre décision (saisie libre)" else sel_type.split(" (")[0]
            d_nom = st.text_input("Intitulé de la décision", value=default_label, placeholder="Ex. Remplacement flotte 5 utilitaires, nouvel outil de production...")
            c1, c2, c3 = st.columns(3)
            with c1:
                d_capex = st.number_input("CAPEX brut / coût immédiat (k€)", min_value=0.0, value=float(preset["capex_brut_ke"]), step=10.0)
                d_cofin = st.number_input("Aides / subventions / CEE (k€)", min_value=0.0, value=float(preset["cofinancements_verts_ke"]), step=10.0)
            with c2:
                d_opex = st.number_input("Variation OPEX hors énergie (k€/an, '-' = économie)", value=float(preset["opex_annuel_var_ke"]), step=5.0)
                d_rebond = st.slider("Effet rebond / prudence (%)", 0.0, 60.0, float(preset["effet_rebond_pct"]), 5.0)
            with c3:
                d_ges = st.number_input("GES évités / réduits (tCO2e/an)", min_value=0.0, value=float(preset["ges_evites_projet_t"]), step=5.0)
                d_mwh = st.number_input("Gain d'énergie (MWh/an)", min_value=0.0, value=float(preset["gain_energie_mwh"]), step=10.0)
            d_note = st.text_input("Hypothèse ou commentaire libre", value="" if sel_type == "Autre décision (saisie libre)" else preset["vigilance"])
            if st.form_submit_button("Ajouter cette décision au dossier"):
                if not isinstance(dossier.get("decisions_liste"), list):
                    dossier["decisions_liste"] = []
                dossier["decisions_liste"].append({
                    "nom": d_nom.strip() or sel_type,
                    "type_decision": sel_type,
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
                "Var. OPEX (k€/an)": x.get("opex_annuel_var_ke", 0.0),
                "GES évités bruts (t/an)": x.get("ges_evites_projet_t", 0.0),
                "Effet rebond (%)": x.get("effet_rebond_pct", 0.0),
                "Gain énergie (MWh/an)": x.get("gain_energie_mwh", 0.0),
            } for x in liste_dec])
            st.dataframe(df_d, use_container_width=True, hide_index=True)
            b_del1, b_del2 = st.columns([1, 3])
            with b_del1:
                if st.button("Supprimer la dernière décision", key=f"del_last_dec_{dossier['id']}"):
                    dossier["decisions_liste"].pop()
                    st.rerun()
            with b_del2:
                if st.button("Vider toutes les décisions", key=f"clear_dec_{dossier['id']}"):
                    dossier["decisions_liste"] = []
                    st.rerun()
        else:
            st.info("Aucune décision enregistrée : l'outil modélise la trajectoire tendancielle (sans action). Ajoutez une décision ci-dessus pour simuler son impact.")

        st.divider()
        st.markdown("#### Objectif de réduction & Compensation encadrée (sur le résiduel)")
        o1, o2 = st.columns(2)
        with o1:
            dossier["objectif_reduction_ges_pct"] = st.slider("Objectif de réduction des émissions à l'horizon (%)", 0.0, 90.0, float(dossier["objectif_reduction_ges_pct"]), 1.0, key=f"objg_{dossier['id']}")
            dossier["compensation_active"] = st.checkbox("Activer la logique de compensation sur le résiduel", value=bool(dossier["compensation_active"]), key=f"compa_{dossier['id']}")
        with o2:
            if dossier["compensation_active"]:
                dossier["part_compensee_objectif_pct"] = st.slider("Part des émissions restantes compensée (%)", 0.0, 100.0, float(dossier["part_compensee_objectif_pct"]), 1.0, key=f"pcomp_{dossier['id']}")
                dossier["cout_compensation_eur_t"] = st.number_input("Coût unitaire de compensation (€ / tCO2e)", min_value=0.0, value=float(dossier["cout_compensation_eur_t"]), step=5.0, key=f"ccomp_{dossier['id']}")
                dossier["qualite_compensation_ok"] = st.checkbox("Critères de qualité, additionnalité & traçabilité vérifiés", value=bool(dossier["qualite_compensation_ok"]), key=f"qcomp_{dossier['id']}")

        calc_t2 = calculer_vert(dossier)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("CAPEX net cumulé", f"{calc_t2['capex_net_ke']:.0f} k€")
        m2.metric("GES évités nets", f"{calc_t2['ges_evites']:.0f} t/an", f"{calc_t2['reduction_reelle_pct']:.1f} % vs T0")
        m3.metric("Var. nette OPEX", f"{calc_t2['opex_total_var_ke']:+.1f} k€/an")
        m4.metric("Coût comp. / Résiduel", f"{calc_t2['cout_annuel_comp_ke']:.1f} k€/an", f"{calc_t2['ges_residuel_final_t']:.1f} t/an")

    with t3:
        st.subheader("Vérification des normes & obligations réglementaires")
        p_info = PROFILS_ENTITE.get(dossier["profil_entite"], list(PROFILS_ENTITE.values())[0])
        st.info(f"**Cadres de référence ({dossier['profil_entite']}) :** {p_info['cadre_type']}")

        choix_reg = ["Oui", "Partiel", "Non", "Non applicable"]
        r1, r2 = st.columns(2)
        with r1:
            dossier["reg_decret_tertiaire"] = st.selectbox("Décret Tertiaire / OPERAT (sites tertiaires ≥ 1 000 m²)", choix_reg, index=choix_reg.index(dossier["reg_decret_tertiaire"]) if dossier["reg_decret_tertiaire"] in choix_reg else 1, key=f"rdt_{dossier['id']}")
            dossier["reg_audit_sme_energie"] = st.selectbox("Audit énergétique réglementaire / SME (ISO 50001)", choix_reg, index=choix_reg.index(dossier["reg_audit_sme_energie"]) if dossier["reg_audit_sme_energie"] in choix_reg else 1, key=f"raud_{dossier['id']}")
            dossier["reg_decret_bacs"] = st.selectbox("Décret BACS (pilotage / régulation CVC)", choix_reg, index=choix_reg.index(dossier["reg_decret_bacs"]) if dossier["reg_decret_bacs"] in choix_reg else 1, key=f"rbacs_{dossier['id']}")
        with r2:
            dossier["reg_taxonomie_dnsh"] = st.selectbox("Taxonomie européenne & principe DNSH", choix_reg, index=choix_reg.index(dossier["reg_taxonomie_dnsh"]) if dossier["reg_taxonomie_dnsh"] in choix_reg else 1, key=f"rtax_{dossier['id']}")
            dossier["reg_cadre_specifique"] = st.selectbox("Cadre spécifique (SPASER/14CE, CSRD/ESRS ou ESUS/ODD)", choix_reg, index=choix_reg.index(dossier["reg_cadre_specifique"]) if dossier["reg_cadre_specifique"] in choix_reg else 1, key=f"rcad_{dossier['id']}")

        bilan_t3 = evaluer_vert_complet(dossier)
        st.dataframe(pd.DataFrame(bilan_t3["controles_reg"]), use_container_width=True, hide_index=True)

    with t4:
        bilan = evaluer_vert_complet(dossier)
        c1, c2, c3 = st.columns(3)
        c1.metric("Note globale pondérée / 100", f"{bilan['score_pondere']:.1f} / 100", f"{bilan['ecart_seuil']:+.1f} vs 65")
        c2.metric("Avis expert (amont comité)", bilan["statut"])
        c3.metric("Red Flags totaux", str(bilan["nb_rf_total"]))

        st.info(f"**Pourquoi ce n'est pas une moyenne simple :** {bilan['explication_note']}")

        st.divider()
        st.subheader("Suivi de trajectoire (Rétrospectif → T0 → Projection)")
        render_trajectoire_chart(bilan["trajectoire_df"], bilan["calc"]["comp_active"])
        with st.expander("📊 Voir le détail chiffré année par année (émissions, CAPEX, OPEX cumulés)", expanded=False):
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
