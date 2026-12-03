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
            "id": "vert-coll-mobilite",
            "nom_cible": "Agglomération — Arbitrage Métro vs Piste cyclable",
            "profil_entite": "Collectivité territoriale",
            "code_postal": "35000",
            "code_naf": "84.11Z",
            "contexte_projet": "Arbitrage d'infrastructure de mobilité structurante sur le bassin de vie : comparaison d'un projet de ligne/extension de métro (fort CAPEX et génie civil) et d'un réseau structurant de pistes cyclables sécurisées.",
            "activer_retrospectif": True,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 14200.0,
            "ges_retro_n1_t": 13550.0,
            "conso_retro_n3_mwh": 28500.0,
            "conso_retro_n1_mwh": 26800.0,
            "bilan_retro_note": "Baisse modérée des émissions (-4,6 %) sur N-3 / N-1 : gains sur l'éclairage public LED mais hausse des déplacements périurbains et dette thermique des équipements anciens.",
            "ges_brut_t0_t": 13200.0,
            "energie_t0_mwh": 26200.0,
            "prix_energie_eur_mwh": 135.0,
            "part_verte_depenses_pct": 38.0,
            "dette_thermique_ke": 4200.0,
            "taux_valorisation_dechets_pct": 54.0,
            "sobriete_fonciere_pct": 62.0,
            "preuves_validees": True,
            "horizon_ans": 10,
            "option_mobilite": "Piste cyclable structurante (réseau sécurisé)",
            "capex_brut_ke": 18500.0,
            "cofinancements_verts_ke": 7400.0,
            "opex_annuel_var_ke": -320.0,
            "ges_evites_projet_t": 2450.0,
            "gain_energie_mwh": 1900.0,
            "objectif_reduction_ges_pct": 30.0,
            "compensation_active": True,
            "part_compensee_objectif_pct": 12.0,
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
            "id": "vert-pme-industrie",
            "nom_cible": "SAS Armor Matériaux & Énergie",
            "profil_entite": "Entreprise (PME / ETI)",
            "code_postal": "22000",
            "code_naf": "25.11Z",
            "contexte_projet": "Plan de décarbonation d'un site industriel : électrification partielle, récupération de chaleur fatale, rénovation thermique d'un hall de 3 400 m² et tri/réemploi des chutes.",
            "activer_retrospectif": True,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 3100.0,
            "ges_retro_n1_t": 2890.0,
            "conso_retro_n3_mwh": 6400.0,
            "conso_retro_n1_mwh": 6050.0,
            "bilan_retro_note": "Exposition marquée au gaz et à l'électricité industrielle ; premiers travaux d'isolation engagés mais marge encore sensible aux prix de l'énergie.",
            "ges_brut_t0_t": 2820.0,
            "energie_t0_mwh": 5900.0,
            "prix_energie_eur_mwh": 120.0,
            "part_verte_depenses_pct": 44.0,
            "dette_thermique_ke": 950.0,
            "taux_valorisation_dechets_pct": 76.0,
            "sobriete_fonciere_pct": 85.0,
            "preuves_validees": True,
            "horizon_ans": 5,
            "option_mobilite": "Sans objet (site industriel / logistique)",
            "capex_brut_ke": 1400.0,
            "cofinancements_verts_ke": 480.0,
            "opex_annuel_var_ke": -185.0,
            "ges_evites_projet_t": 780.0,
            "gain_energie_mwh": 1250.0,
            "objectif_reduction_ges_pct": 35.0,
            "compensation_active": True,
            "part_compensee_objectif_pct": 8.0,
            "cout_compensation_eur_t": 50.0,
            "qualite_compensation_ok": True,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Partiel",
            "reg_decret_bacs": "Non",
            "reg_taxonomie_dnsh": "Partiel",
            "reg_cadre_specifique": "Oui",
            "nb_red_flags_manuels": 0,
            "nb_vigilances_manuelles": 1,
            "diagnostic_editable": "",
            "recommandations_editables": "",
            "avis_editable": "",
        },
        {
            "id": "vert-ess-tiers-lieu",
            "nom_cible": "SCIC Tiers-Lieu & Réemploi Solidaire",
            "profil_entite": "Structure ESS",
            "code_postal": "44000",
            "code_naf": "68.20B",
            "contexte_projet": "Réhabilitation d'une friche existante (2 200 m²) pour accueillir un tiers-lieu d'activité, une recyclerie/matériauthèque et des ateliers d'insertion.",
            "activer_retrospectif": False,
            "activer_etat_lieux": True,
            "activer_projection": True,
            "ges_retro_n3_t": 480.0,
            "ges_retro_n1_t": 440.0,
            "conso_retro_n3_mwh": 920.0,
            "conso_retro_n1_mwh": 870.0,
            "bilan_retro_note": "Audit ciblé sur la mise en service et la trajectoire d'exploitation sans historique long.",
            "ges_brut_t0_t": 420.0,
            "energie_t0_mwh": 840.0,
            "prix_energie_eur_mwh": 140.0,
            "part_verte_depenses_pct": 72.0,
            "dette_thermique_ke": 680.0,
            "taux_valorisation_dechets_pct": 82.0,
            "sobriete_fonciere_pct": 95.0,
            "preuves_validees": False,
            "horizon_ans": 5,
            "option_mobilite": "Sans objet (site industriel / logistique)",
            "capex_brut_ke": 750.0,
            "cofinancements_verts_ke": 340.0,
            "opex_annuel_var_ke": -48.0,
            "ges_evites_projet_t": 195.0,
            "gain_energie_mwh": 310.0,
            "objectif_reduction_ges_pct": 45.0,
            "compensation_active": False,
            "part_compensee_objectif_pct": 0.0,
            "cout_compensation_eur_t": 40.0,
            "qualite_compensation_ok": True,
            "reg_decret_tertiaire": "Oui",
            "reg_audit_sme_energie": "Non applicable",
            "reg_decret_bacs": "Partiel",
            "reg_taxonomie_dnsh": "Oui",
            "reg_cadre_specifique": "Partiel",
            "nb_red_flags_manuels": 0,
            "nb_vigilances_manuelles": 2,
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
        f'color: #bfdbfe;">{html.escape(NOM_SOLUTION)} • TRAJECTOIRE, NORMES, OBJECTIFS &amp; COMPENSATION</div>'
        f'<div style="font-size: 22px; font-weight: 800; margin: 4px 0 4px 0; color: #ffffff;">'
        f'{nom} <span style="font-size: 14px; font-weight: 500; color: #dbeafe;">({profil})</span></div>'
        f'<div style="font-size: 12px; font-style: italic; color: #eff6ff; margin-bottom: 6px;">'
        f'{html.escape(SIGNATURE_SOLUTION)}</div>'
        f'<div style="font-size: 12px; color: #dbeafe;">'
        f'NAF : <strong style="color:#ffffff;">{naf}</strong> • '
        f'CP : <strong style="color:#ffffff;">{cp}</strong> • '
        f'Seuil positif : <strong style="color:#ffffff;">{SEUIL_POSITIF:.0f}/100</strong></div>'
        f'</div>'
        f'{badge_droite}'
        f'</div>'
    )
    st.markdown(bandeau_html, unsafe_allow_html=True)


def calculer_vert(dossier: Dict[str, Any]) -> Dict[str, Any]:
    ges_n3 = max(0.0, float(dossier.get("ges_retro_n3_t", 0.0)))
    ges_n1 = max(0.0, float(dossier.get("ges_retro_n1_t", 0.0)))
    var_ges_retro_pct = round(((ges_n1 - ges_n3) / ges_n3) * 100.0, 1) if ges_n3 > 0 else 0.0

    conso_n3 = max(0.0, float(dossier.get("conso_retro_n3_mwh", 0.0)))
    conso_n1 = max(0.0, float(dossier.get("conso_retro_n1_mwh", 0.0)))
    var_conso_retro_pct = round(((conso_n1 - conso_n3) / conso_n3) * 100.0, 1) if conso_n3 > 0 else 0.0

    ges_t0 = max(0.0, float(dossier.get("ges_brut_t0_t", 0.0)))
    energie_t0 = max(0.0, float(dossier.get("energie_t0_mwh", 0.0)))
    prix_mwh = max(0.0, float(dossier.get("prix_energie_eur_mwh", 130.0)))
    facture_energie_t0_ke = round((energie_t0 * prix_mwh) / 1000.0, 1)

    horizon = max(1, int(dossier.get("horizon_ans", 5)))
    capex_brut = max(0.0, float(dossier.get("capex_brut_ke", 0.0)))
    cofin_verts = min(capex_brut, max(0.0, float(dossier.get("cofinancements_verts_ke", 0.0))))
    capex_net_ke = round(capex_brut - cofin_verts, 1)

    ges_evites = max(0.0, float(dossier.get("ges_evites_projet_t", 0.0)))
    gain_mwh = max(0.0, float(dossier.get("gain_energie_mwh", 0.0)))
    gain_energie_opex_ke = round((gain_mwh * prix_mwh) / 1000.0, 1)
    opex_var_ke = float(dossier.get("opex_annuel_var_ke", 0.0))

    ges_cumules_evites = ges_evites * horizon
    cout_abattement_eur_t = round((capex_net_ke * 1000.0) / ges_cumules_evites, 0) if ges_cumules_evites > 0 else 0.0

    obj_red_pct = float(dossier.get("objectif_reduction_ges_pct", 30.0))
    ges_cible_horizon_t = round(max(0.0, ges_t0 * (1.0 - obj_red_pct / 100.0)), 1)
    ges_projete_apres_reduction_t = round(max(0.0, ges_t0 - ges_evites), 1)
    reduction_reelle_pct = round((ges_evites / ges_t0) * 100.0, 1) if ges_t0 > 0 else 0.0

    comp_active = bool(dossier.get("compensation_active", False))
    part_comp_pct = float(dossier.get("part_compensee_objectif_pct", 0.0)) if comp_active else 0.0
    cout_comp_t = max(0.0, float(dossier.get("cout_compensation_eur_t", 45.0)))
    tonnes_compensees_t = round(ges_projete_apres_reduction_t * (part_comp_pct / 100.0), 1) if comp_active else 0.0
    cout_annuel_comp_ke = round((tonnes_compensees_t * cout_comp_t) / 1000.0, 1)
    ges_residuel_final_t = round(max(0.0, ges_projete_apres_reduction_t - tonnes_compensees_t), 1)

    return {
        "var_ges_retro_pct": var_ges_retro_pct,
        "var_conso_retro_pct": var_conso_retro_pct,
        "ges_t0": ges_t0,
        "energie_t0": energie_t0,
        "facture_energie_t0_ke": facture_energie_t0_ke,
        "horizon": horizon,
        "capex_brut": capex_brut,
        "cofin_verts": cofin_verts,
        "capex_net_ke": capex_net_ke,
        "ges_evites": ges_evites,
        "gain_mwh": gain_mwh,
        "gain_energie_opex_ke": gain_energie_opex_ke,
        "opex_var_ke": opex_var_ke,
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
            red_flags_auto.append(f"Non-conformité réglementaire identifiée : {lib}.")
            action = "Plan de mise en conformité immédiat requis."
        elif etat == "Partiel":
            statut = "⚠️ En cours / Partiel"
            vigilances_auto.append(f"Conformité partielle à finaliser : {lib}.")
            action = "Sécuriser le calendrier et les pièces justificatives."
        elif etat == "Oui":
            statut = "✅ Conforme / Maîtrisé"
            action = "Maintien de la veille et des preuves."
        else:
            statut = "ℹ️ Non applicable au périmètre"
            action = "Vérification périodique des seuils."
        controles_reg.append({
            "Exigence réglementaire / référentiel": lib,
            "État constaté": etat,
            "Statut": statut,
            "Action requise": action,
        })

    if float(dossier.get("dette_thermique_ke", 0.0)) > 800.0 and float(dossier.get("part_verte_depenses_pct", 0.0)) < 40.0:
        red_flags_auto.append("Dette thermique importante sans part verte suffisante dans les investissements.")

    if calc["reduction_reelle_pct"] + 2.0 < calc["obj_red_pct"]:
        vigilances_auto.append(
            f"Écart entre la réduction réelle projetée ({calc['reduction_reelle_pct']:.1f} %) et l'objectif affiché ({calc['obj_red_pct']:.0f} %)."
        )

    if calc["comp_active"]:
        if not bool(dossier.get("qualite_compensation_ok", True)):
            red_flags_auto.append("Compensation envisagée sans critères de qualité / additionnalité / traçabilité validés.")
        if calc["part_comp_pct"] > 25.0 and calc["reduction_reelle_pct"] < 15.0:
            red_flags_auto.append(
                f"Recours excessif à la compensation ({calc['part_comp_pct']:.0f} %) avec faible réduction à la source ({calc['reduction_reelle_pct']:.1f} %)."
            )
        elif calc["part_comp_pct"] > 15.0:
            vigilances_auto.append(f"Part de compensation significative ({calc['part_comp_pct']:.0f} %) : vérifier le budget annuel ({calc['cout_annuel_comp_ke']:.1f} k€/an).")

    if str(dossier.get("profil_entite", "")) == "Collectivité territoriale":
        opt = str(dossier.get("option_mobilite", ""))
        if "Métro" in opt:
            vigilances_auto.append(
                "Option Métro : CAPEX et empreinte carbone de construction lourds ; vérifier la soutenabilité dette/OPEX et le calendrier de mise en service."
            )
        elif "Piste cyclable" in opt:
            vigilances_auto.append(
                "Option Piste cyclable : CAPEX et empreinte de construction modérés ; surveiller le report modal effectif et la continuité d'itinéraire."
            )

    preuves_ok = bool(dossier.get("preuves_validees", True))
    nb_rf_total = len(red_flags_auto) + int(dossier.get("nb_red_flags_manuels", 0))
    nb_vig_total = len(vigilances_auto) + int(dossier.get("nb_vigilances_manuelles", 0))

    axe_carbone_ap = 80.0
    axe_carbone_pond = max(25.0, min(92.0, 58.0 + calc["reduction_reelle_pct"] * 0.8 - (10.0 if calc["comp_active"] and calc["part_comp_pct"] > 25.0 else 0.0)))

    axe_energie_ap = 82.0
    axe_energie_pond = max(25.0, min(92.0, 62.0 + (12.0 if calc["gain_mwh"] > 0 else -10.0) - (10.0 if float(dossier.get("dette_thermique_ke", 0.0)) > 1500.0 else 0.0)))

    axe_ress_ap = 80.0
    axe_ress_pond = max(25.0, min(92.0, 0.5 * float(dossier.get("taux_valorisation_dechets_pct", 50.0)) + 0.35 * float(dossier.get("sobriete_fonciere_pct", 60.0)) + 10.0))

    nb_non_conf = sum(1 for _, e in reg_items if e == "Non")
    nb_part = sum(1 for _, e in reg_items if e == "Partiel")
    axe_normes_ap = 85.0
    axe_normes_pond = max(20.0, 90.0 - nb_non_conf * 20.0 - nb_part * 8.0)

    axe_preuves_ap = 85.0
    axe_preuves_pond = 80.0 if preuves_ok else 45.0

    score_brut = round((axe_carbone_pond + axe_energie_pond + axe_ress_pond + axe_normes_pond) / 4.0 + 5.0, 1)
    score_brut = min(92.0, max(35.0, score_brut))

    retenue_preuves = 0.0 if preuves_ok else 8.0
    retenue_rf = round(nb_rf_total * 9.0, 1)
    retenue_vig = round(min(12.0, nb_vig_total * 2.0), 1)
    total_retenues = round(retenue_preuves + retenue_rf + retenue_vig, 1)

    score_pondere = round(max(0.0, min(100.0, score_brut - total_retenues)), 1)
    ecart_seuil = round(score_pondere - SEUIL_POSITIF, 1)

    explication_note = (
        f"Note pondérée (et non une moyenne simple des axes) : base environnementale {score_brut:.1f}/100 "
        f"- retenues ciblées {total_retenues:.1f} pt (Red Flags : -{retenue_rf:.1f}, vigilances : -{retenue_vig:.1f}, "
        f"preuves : -{retenue_preuves:.1f}) = {score_pondere:.1f}/100."
    )

    conditions_liste = [
        {
            "libelle": f"Note pondérée supérieure ou égale à {SEUIL_POSITIF:.0f}/100",
            "validee": score_pondere >= SEUIL_POSITIF,
            "detail": f"{score_pondere:.1f}/100 ({ecart_seuil:+.1f} pt vs seuil)",
        },
        {
            "libelle": "Absence de Red Flag environnemental ou réglementaire bloquant",
            "validee": nb_rf_total == 0,
            "detail": "Aucun Red Flag bloquant" if nb_rf_total == 0 else f"{nb_rf_total} Red Flag(s) détecté(s)",
        },
        {
            "libelle": "Trajectoire de réduction réelle & cofinancements verts structurés",
            "validee": calc["ges_evites"] > 0 and calc["cofin_verts"] >= 0,
            "detail": f"GES évités : {calc['ges_evites']:.0f} t/an | Cofinancements : {calc['cofin_verts']:.0f} k€",
        },
        {
            "libelle": "Pièces justificatives environnementales & réglementaires validées",
            "validee": preuves_ok,
            "detail": "Socle probant validé" if preuves_ok else "Justificatifs à consolider",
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
        "Note globale",
    ]
    valeurs_apriori = [
        round(axe_carbone_ap, 1),
        round(axe_energie_ap, 1),
        round(axe_ress_ap, 1),
        round(axe_normes_ap, 1),
        round(axe_preuves_ap, 1),
        round(min(95.0, (axe_carbone_ap + axe_energie_ap + axe_ress_ap + axe_normes_ap) / 4.0), 1),
    ]
    valeurs_ponderees = [
        round(axe_carbone_pond, 1),
        round(axe_energie_pond, 1),
        round(axe_ress_pond, 1),
        round(axe_normes_pond, 1),
        round(axe_preuves_pond, 1),
        score_pondere,
    ]
    radar = {
        "axes": axes,
        "valeurs_a_priori": valeurs_apriori,
        "valeurs_ponderees": valeurs_ponderees,
        "seuil_reference": [SEUIL_POSITIF] * len(axes),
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
        f"- Profil d'entité : {profil} (NAF {dossier.get('code_naf', '')}).\n"
        f"- Situation à date (T0) : émissions brutes de {calc['ges_t0']:.0f} tCO2e/an et consommation énergétique de {calc['energie_t0']:.0f} MWh/an "
        f"(facture estimée à {calc['facture_energie_t0_ke']:.0f} k€/an) ; dette thermique estimée à {float(dossier.get('dette_thermique_ke', 0.0)):.0f} k€.\n"
        f"- Projection & Décision ({calc['horizon']} ans) : CAPEX brut de {calc['capex_brut']:.0f} k€, cofinancements verts de {calc['cofin_verts']:.0f} k€ "
        f"(CAPEX net {calc['capex_net_ke']:.0f} k€), réduction réelle estimée de {calc['ges_evites']:.0f} tCO2e/an ({calc['reduction_reelle_pct']:.1f} % vs objectif {calc['obj_red_pct']:.0f} %) "
        f"et gain énergétique de {calc['gain_mwh']:.0f} MWh/an ({calc['gain_energie_opex_ke']:.0f} k€/an d'OPEX fluides).\n"
        f"- Compensation : {comp_resume}"
    )

    recos_defaut = (
        f"- [Priorité réduction à la source] Sécuriser d'abord les actions de sobriété et d'efficacité énergétique avant toute compensation "
        f"| À court terme si non suivi : dépendance aux aléas énergétiques ou crédits externes "
        f"| Pour l'avis expert : condition de crédibilité de la trajectoire.\n"
        f"- [Mobilisation des leviers verts] Activer {profil_info['leviers_fin']} "
        f"| À court terme si non suivi : reste à charge CAPEX plus lourd sur le budget/fonds propres "
        f"| Pour l'avis expert : optimisation de l'équation financière du projet.\n"
        f"- [Conformité & traçabilité] Mettre à jour le registre des preuves et échéances ({profil_info['cadre_type']}) "
        f"| À court terme si non suivi : risque de non-conformité ou d'alerte en comité "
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
        f"1. Diagnostic environnemental, trajectoire et objectifs :\n{diag_retenu}\n\n"
        f"2. Red Flags relevés : {rf_texte}\n"
        f"3. Points de vigilance : {vig_texte}\n\n"
        f"4. Recommandations et conséquences pour l'avis expert :\n{recos_retenues}\n\n"
        f"{MENTION_IDENTITE}"
    )
    avis_retenu = str(dossier.get("avis_editable") or "").strip() or avis_defaut

    return {
        "calc": calc,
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
    val_ap = radar["valeurs_a_priori"]
    val_po = radar["valeurs_ponderees"]
    seuil = radar["seuil_reference"]

    cx, cy, r_max = 285, 195, 105
    n = len(axes)
    pts_ap, pts_po, pts_seuil, elems = [], [], [], []

    for r_frac in (0.25, 0.5, 0.65, 1.0):
        ring = []
        for i in range(n):
            ang = -math.pi / 2 + (2 * math.pi * i / n)
            rr = r_max * r_frac
            ring.append(f"{cx + rr * math.cos(ang):.1f},{cy + rr * math.sin(ang):.1f}")
        is_s = abs(r_frac - 0.65) < 0.01
        dash = ' stroke-dasharray="4,3"' if is_s else ""
        col = "#d97706" if is_s else "#e2e8f0"
        sw = "1.5" if is_s else "1.0"
        elems.append(f'<polygon points="{" ".join(ring)}" fill="none" stroke="{col}" stroke-width="{sw}"{dash} />')

    for i, axe in enumerate(axes):
        ang = -math.pi / 2 + (2 * math.pi * i / n)
        ra = (max(0.0, min(100.0, val_ap[i])) / 100.0) * r_max
        rp = (max(0.0, min(100.0, val_po[i])) / 100.0) * r_max
        rs = (max(0.0, min(100.0, seuil[i])) / 100.0) * r_max

        ax_x, ax_y = cx + ra * math.cos(ang), cy + ra * math.sin(ang)
        px_x, py_y = cx + rp * math.cos(ang), cy + rp * math.sin(ang)
        sx_x, sx_y = cx + rs * math.cos(ang), cy + rs * math.sin(ang)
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

        pts_ap.append(f"{ax_x:.1f},{ax_y:.1f}")
        pts_po.append(f"{px_x:.1f},{py_y:.1f}")
        pts_seuil.append(f"{sx_x:.1f},{sx_y:.1f}")

        elems.append(
            f'<line x1="{cx}" y1="{cy}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#cbd5e1" stroke-width="1" />'
            f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="10.5" font-weight="600" text-anchor="{anchor}" fill="#0f172a">'
            f'{html.escape(axe)} (P:{val_po[i]:.0f} / AP:{val_ap[i]:.0f})</text>'
        )

    legende = (
        '<text x="14" y="20" font-size="10.5" fill="#64748b">.. Déclaratif (A priori)</text>'
        '<text x="165" y="20" font-size="10.5" fill="#d97706">- - Seuil attendu (65 %)</text>'
        '<text x="325" y="20" font-size="10.5" fill="#1d4ed8" font-weight="700">— Note pondérée / Vérifiée</text>'
    )
    return (
        f'<svg viewBox="0 0 570 390" width="100%" height="375" xmlns="http://www.w3.org/2000/svg">'
        f'{legende}{"".join(elems)}'
        f'<polygon points="{" ".join(pts_seuil)}" fill="none" stroke="#d97706" stroke-width="1.5" stroke-dasharray="5,3" />'
        f'<polygon points="{" ".join(pts_ap)}" fill="rgba(100,116,139,0.10)" stroke="#64748b" stroke-width="1.5" stroke-dasharray="2,2" />'
        f'<polygon points="{" ".join(pts_po)}" fill="rgba(29,78,216,0.22)" stroke="#1d4ed8" stroke-width="2.2" />'
        f'</svg>'
    )


def render_radar(radar: Dict[str, Any], nom_cible: str) -> None:
    if go is not None:
        axes = radar["axes"]
        fig = go.Figure()
        fig.add_trace(go.Scatterpolar(
            r=radar["valeurs_a_priori"] + [radar["valeurs_a_priori"][0]],
            theta=axes + [axes[0]],
            fill="none",
            name="Déclaratif (A priori)",
            line=dict(color="#64748b", dash="dot"),
        ))
        fig.add_trace(go.Scatterpolar(
            r=radar["seuil_reference"] + [radar["seuil_reference"][0]],
            theta=axes + [axes[0]],
            fill="none",
            name="Seuil attendu (65 %)",
            line=dict(color="#d97706", dash="dash"),
        ))
        fig.add_trace(go.Scatterpolar(
            r=radar["valeurs_ponderees"] + [radar["valeurs_ponderees"][0]],
            theta=axes + [axes[0]],
            fill="toself",
            name=f"Note pondérée ({nom_cible})",
            line=dict(color="#1d4ed8"),
        ))
        fig.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
            showlegend=True,
            height=400,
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
        "GES évités (tCO2e/an)": calc["ges_evites"],
        "CAPEX brut (k€)": calc["capex_brut"],
        "Cofinancements verts (k€)": calc["cofin_verts"],
        "CAPEX net (k€)": calc["capex_net_ke"],
        "Gain OPEX énergie (k€/an)": calc["gain_energie_opex_ke"],
        "Coût abattement (€/tCO2e)": calc["cout_abattement_eur_t"],
        "Compensation active": "Oui" if calc["comp_active"] else "Non",
        "Tonnes compensées (t/an)": calc["tonnes_compensees_t"],
        "Coût annuel compensation (k€/an)": calc["cout_annuel_comp_ke"],
    }])
    df_reg = pd.DataFrame(bilan["controles_reg"])
    df_avis = pd.DataFrame([{
        "Diagnostic": bilan["diag_retenu"],
        "Recommandations": bilan["recos_retenues"],
        "Avis expert complet": bilan["avis_retenu"],
    }])

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_synth.to_excel(writer, sheet_name="Synthese_Vert", index=False)
        df_reg.to_excel(writer, sheet_name="Conformite_Normes", index=False)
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
      <div class="brand">{html.escape(NOM_SOLUTION)} • TBI-RU TRAJECTOIRE, NORMES, OBJECTIFS &amp; COMPENSATION</div>
      <h1>{nom} <span style="font-weight:400; color:#dbeafe;">({profil})</span></h1>
      <div style="color:#dbeafe;">GES évités : <strong>{calc['ges_evites']:.0f} t/an</strong> • CAPEX net : <strong>{calc['capex_net_ke']:.0f} k€</strong> • Gain OPEX énergie : <strong>{calc['gain_energie_opex_ke']:.0f} k€/an</strong> • Résiduel : <strong>{calc['ges_residuel_final_t']:.1f} t/an</strong></div>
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
      <h2>Toile d'araignée (Déclaratif vs Seuil 65% vs Note pondérée)</h2>
      {radar_svg}
    </div>
    <div class="box">
      <h2>Conditions cumulatives &amp; Repères</h2>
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
                    "bilan_retro_note": "",
                    "ges_brut_t0_t": 1100.0,
                    "energie_t0_mwh": 2200.0,
                    "prix_energie_eur_mwh": 130.0,
                    "part_verte_depenses_pct": 45.0,
                    "dette_thermique_ke": 500.0,
                    "taux_valorisation_dechets_pct": 60.0,
                    "sobriete_fonciere_pct": 75.0,
                    "preuves_validees": True,
                    "horizon_ans": 5,
                    "option_mobilite": "Piste cyclable structurante (réseau sécurisé)",
                    "capex_brut_ke": 800.0,
                    "cofinancements_verts_ke": 250.0,
                    "opex_annuel_var_ke": -45.0,
                    "ges_evites_projet_t": 220.0,
                    "gain_energie_mwh": 350.0,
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
            "GES T0 (t/an)": c["ges_t0"],
            "GES évités (t/an)": c["ges_evites"],
            "CAPEX net (k€)": c["capex_net_ke"],
            "Gain OPEX énergie (k€/an)": c["gain_energie_opex_ke"],
            "Red Flags": b["nb_rf_total"],
            "Note pondérée (/100)": b["score_pondere"],
            "Avis expert": b["statut"],
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True)


def render_audit_vert(dossier: Dict[str, Any]) -> None:
    bilan_init = evaluer_vert_complet(dossier)
    render_bandeau_bleu(dossier, bilan_init)

    t1, t2, t3, t4 = st.tabs([
        "1. Horizons (Rétro / T0 / Projection)",
        "2. Décision, Objectifs & Compensation",
        "3. Normes & Réglementation",
        "4. Synthèse, Radar & Avis Expert",
    ])

    with t1:
        st.subheader("Activation modulaire des 3 horizons temporels (ensemble ou séparément)")
        p_col1, p_col2, p_col3 = st.columns([1.4, 0.8, 0.8])
        with p_col1:
            profils = list(PROFILS_ENTITE.keys())
            idx_p = profils.index(dossier["profil_entite"]) if dossier["profil_entite"] in profils else 0
            dossier["profil_entite"] = st.selectbox("Profil d'entité", options=profils, index=idx_p, key=f"prof_{dossier['id']}")
        with p_col2:
            dossier["code_naf"] = st.text_input("Code NAF / Type", value=str(dossier["code_naf"]), key=f"vnaf_{dossier['id']}")
        with p_col3:
            dossier["preuves_validees"] = st.checkbox("Preuves / audits validés", value=bool(dossier["preuves_validees"]), key=f"vprv_{dossier['id']}")

        dossier["contexte_projet"] = st.text_area("Contexte et périmètre de la mission / décision", value=str(dossier.get("contexte_projet", "")), height=68, key=f"vctx_{dossier['id']}")

        m_col1, m_col2, m_col3 = st.columns(3)
        with m_col1:
            dossier["activer_retrospectif"] = st.checkbox("1. Rétrospectif (N-3 → N-1)", value=bool(dossier["activer_retrospectif"]), key=f"act_r_{dossier['id']}")
            if dossier["activer_retrospectif"]:
                dossier["ges_retro_n3_t"] = st.number_input("GES historiques N-3 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_retro_n3_t"]), step=50.0, key=f"gn3_{dossier['id']}")
                dossier["ges_retro_n1_t"] = st.number_input("GES historiques N-1 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_retro_n1_t"]), step=50.0, key=f"gn1_{dossier['id']}")
                dossier["conso_retro_n3_mwh"] = st.number_input("Énergie N-3 (MWh/an)", min_value=0.0, value=float(dossier["conso_retro_n3_mwh"]), step=100.0, key=f"cn3_{dossier['id']}")
                dossier["conso_retro_n1_mwh"] = st.number_input("Énergie N-1 (MWh/an)", min_value=0.0, value=float(dossier["conso_retro_n1_mwh"]), step=100.0, key=f"cn1_{dossier['id']}")
        with m_col2:
            dossier["activer_etat_lieux"] = st.checkbox("2. État des lieux à date (T0)", value=bool(dossier["activer_etat_lieux"]), key=f"act_e_{dossier['id']}")
            if dossier["activer_etat_lieux"]:
                dossier["ges_brut_t0_t"] = st.number_input("GES bruts à date T0 (tCO2e/an)", min_value=0.0, value=float(dossier["ges_brut_t0_t"]), step=50.0, key=f"gt0_{dossier['id']}")
                dossier["energie_t0_mwh"] = st.number_input("Consommation énergie T0 (MWh/an)", min_value=0.0, value=float(dossier["energie_t0_mwh"]), step=100.0, key=f"et0_{dossier['id']}")
                dossier["prix_energie_eur_mwh"] = st.number_input("Coût moyen énergie (€/MWh)", min_value=0.0, value=float(dossier["prix_energie_eur_mwh"]), step=5.0, key=f"pe_{dossier['id']}")
                dossier["dette_thermique_ke"] = st.number_input("Dette thermique / bâti à rénover (k€)", min_value=0.0, value=float(dossier["dette_thermique_ke"]), step=50.0, key=f"dt_{dossier['id']}")
        with m_col3:
            dossier["activer_projection"] = st.checkbox("3. Projection sur la durée", value=bool(dossier["activer_projection"]), key=f"act_p_{dossier['id']}")
            if dossier["activer_projection"]:
                dossier["horizon_ans"] = st.number_input("Horizon de projection (années)", 1, 20, int(dossier["horizon_ans"]), 1, key=f"hor_{dossier['id']}")
                dossier["part_verte_depenses_pct"] = st.slider("Part verte des dépenses / investissements (%)", 0.0, 100.0, float(dossier["part_verte_depenses_pct"]), 1.0, key=f"pv_pct_{dossier['id']}")
                dossier["taux_valorisation_dechets_pct"] = st.slider("Valorisation déchets / circularité (%)", 0.0, 100.0, float(dossier["taux_valorisation_dechets_pct"]), 1.0, key=f"dec_{dossier['id']}")
                dossier["sobriete_fonciere_pct"] = st.slider("Sobriété foncière / réemploi bâti (%)", 0.0, 100.0, float(dossier["sobriete_fonciere_pct"]), 1.0, key=f"sob_{dossier['id']}")

        calc_t1 = calculer_vert(dossier)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Évolution GES rétro", f"{calc_t1['var_ges_retro_pct']:+.1f} %")
        k2.metric("Facture énergie T0", f"{calc_t1['facture_energie_t0_ke']:.0f} k€/an")
        k3.metric("GES à date T0", f"{calc_t1['ges_t0']:.0f} t/an")
        k4.metric("Horizon projeté", f"{calc_t1['horizon']} ans")

    with t2:
        st.subheader("Variables de décision, objectifs cibles & logique de compensation")
        if dossier["profil_entite"] == "Collectivité territoriale":
            opts_mob = ["Piste cyclable structurante (réseau sécurisé)", "Ligne / extension de métro (transport lourd)", "Mix vélo + transport collectif"]
            idx_m = opts_mob.index(dossier.get("option_mobilite", opts_mob[0])) if dossier.get("option_mobilite") in opts_mob else 0
            dossier["option_mobilite"] = st.selectbox("Simulation mobilité territoriale (Métro vs Piste cyclable)", options=opts_mob, index=idx_m, key=f"mob_{dossier['id']}")
            if "Métro" in dossier["option_mobilite"]:
                st.warning("**Lecture Métro :** CAPEX et empreinte carbone de génie civil lourds au départ, mais forte capacité voyageurs en exploitation et transformation structurante de la mobilité.")
            elif "Piste cyclable" in dossier["option_mobilite"]:
                st.info("**Lecture Piste cyclable :** CAPEX et empreinte de construction nettement plus faibles, mise en œuvre plus rapide ; impact carbone conditionné au report modal réel et à la continuité d'itinéraire.")

        d_col1, d_col2 = st.columns(2)
        with d_col1:
            st.markdown("**Variables de décision & d'investissement**")
            dossier["capex_brut_ke"] = st.number_input("CAPEX brut du projet / plan (k€)", min_value=0.0, value=float(dossier["capex_brut_ke"]), step=100.0, key=f"cbr_{dossier['id']}")
            dossier["cofinancements_verts_ke"] = st.number_input("Cofinancements verts (Fonds Vert, ADEME, CEE, CDC) (k€)", min_value=0.0, value=float(dossier["cofinancements_verts_ke"]), step=50.0, key=f"cof_{dossier['id']}")
            dossier["opex_annuel_var_ke"] = st.number_input("Variation nette d'OPEX hors énergie (k€/an, négatif = économie)", value=float(dossier["opex_annuel_var_ke"]), step=10.0, key=f"opxv_{dossier['id']}")
            dossier["ges_evites_projet_t"] = st.number_input("GES évités / réduits par l'action (tCO2e/an)", min_value=0.0, value=float(dossier["ges_evites_projet_t"]), step=20.0, key=f"gev_{dossier['id']}")
            dossier["gain_energie_mwh"] = st.number_input("Économies d'énergie liées au projet (MWh/an)", min_value=0.0, value=float(dossier["gain_energie_mwh"]), step=50.0, key=f"gmwh_{dossier['id']}")
        with d_col2:
            st.markdown("**Objectifs & Compensation encadrée (après réduction)**")
            dossier["objectif_reduction_ges_pct"] = st.slider("Objectif de réduction des émissions (%)", 0.0, 90.0, float(dossier["objectif_reduction_ges_pct"]), 1.0, key=f"objg_{dossier['id']}")
            dossier["compensation_active"] = st.checkbox("Activer le volet de compensation sur le résiduel", value=bool(dossier["compensation_active"]), key=f"compa_{dossier['id']}")
            if dossier["compensation_active"]:
                dossier["part_compensee_objectif_pct"] = st.slider("Part des émissions restantes compensée (%)", 0.0, 100.0, float(dossier["part_compensee_objectif_pct"]), 1.0, key=f"pcomp_{dossier['id']}")
                dossier["cout_compensation_eur_t"] = st.number_input("Coût unitaire de compensation (€ / tCO2e)", min_value=0.0, value=float(dossier["cout_compensation_eur_t"]), step=5.0, key=f"ccomp_{dossier['id']}")
                dossier["qualite_compensation_ok"] = st.checkbox("Critères de qualité, additionnalité & traçabilité vérifiés", value=bool(dossier["qualite_compensation_ok"]), key=f"qcomp_{dossier['id']}")

        calc_t2 = calculer_vert(dossier)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("CAPEX net", f"{calc_t2['capex_net_ke']:.0f} k€", f"Cofin. {calc_t2['cofin_verts']:.0f} k€")
        c2.metric("Gain OPEX énergie", f"{calc_t2['gain_energie_opex_ke']:.0f} k€/an")
        c3.metric("Coût abattement", f"{calc_t2['cout_abattement_eur_t']:.0f} €/tCO2e")
        c4.metric("Coût annuel comp.", f"{calc_t2['cout_annuel_comp_ke']:.1f} k€/an", f"Résiduel {calc_t2['ges_residuel_final_t']:.1f} t/an")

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
        c1.metric("Note pondérée / 100", f"{bilan['score_pondere']:.1f} / 100", f"{bilan['ecart_seuil']:+.1f} vs 65")
        c2.metric("Avis expert (amont comité)", bilan["statut"])
        c3.metric("Red Flags totaux", str(bilan["nb_rf_total"]))

        st.info(f"**Pourquoi ce n'est pas une moyenne simple :** {bilan['explication_note']}")
        for cond in bilan["conditions_liste"]:
            st.markdown(f"- {'✅' if cond['validee'] else '❌'} **{cond['libelle']}** — {cond['detail']}")

        st.divider()
        col_r, col_f = st.columns([1.15, 1])
        with col_r:
            st.subheader("Toile d'araignée — Déclaratif vs Seuil 65% vs Note pondérée")
            render_radar(bilan["radar"], dossier["nom_cible"])
        with col_f:
            st.subheader("Red Flags & Vigilances")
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
