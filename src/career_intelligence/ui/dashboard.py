"""Optional local interface; reads and explicitly selected actions use application services."""

import os

import streamlit as st

from career_intelligence.config import load_configuration
from career_intelligence.shared.description import block_markdown
from career_intelligence.shared.opportunities import OpportunityQuery, OpportunityReadError
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.ui.assistant import render_assistant
from career_intelligence.ui.icons import heading, svg
from career_intelligence.ui.labels import option_label
from career_intelligence.ui.profile import render_profile
from career_intelligence.workflows.opportunities import opportunities
from career_intelligence.workflows.profile import ProfileEditError, read_snapshot, refilter_snapshot

DECISIONS = {
    "keep": "Correspondance explicite",
    "review": "Informations à vérifier",
    "exclude": "Écart explicite",
    "not_current": "Filtrage absent ou périmé",
}
VIEWS = {
    "profile": "À explorer",
    "keep": "Correspondances explicites",
    "review": "À vérifier",
    "all": "Toutes les offres",
    "exclude": "Écarts explicites",
    "not_current": "À actualiser",
}
REASONS = {
    "role_match": "Le titre correspond à un poste recherché.",
    "role_uncertain": "Le titre ne confirme pas le poste recherché.",
    "location_match": "Le lieu correspond à un lieu recherché.",
    "location_uncertain": "Le lieu recherché n'est pas confirmé.",
    "seniority_excluded": "Le titre indique un niveau écarté par la politique de recherche.",
    "seniority_ambiguous": "Le niveau du titre demande une vérification.",
    "work_authorization_requires_review": "L'autorisation de travail reste à vérifier.",
    "experience_requires_review": "L'expérience demandée reste à vérifier.",
    "compensation_filter_disabled": "La configuration ne filtre pas sur la rémunération.",
    "compensation_unknown": "La rémunération n'est pas renseignée de façon comparable.",
    "compensation_threshold_unknown": "Le seuil de rémunération recherché n'est pas renseigné.",
    "compensation_aligned": "La rémunération comparable atteint le seuil configuré.",
    "compensation_below_floor": "La rémunération comparable est sous le seuil configuré.",
    "compensation_not_comparable": "La rémunération disponible n'est pas comparable au seuil.",
    "compensation_ambiguous": "La rémunération reste incertaine par rapport au seuil.",
}
AVAILABILITY = {
    "listed": "Présente à la dernière observation",
    "uncertain": "Disponibilité incertaine",
    "removed_from_source": "Retrait constaté selon la politique de collecte",
}
STATUS = {
    "complete": "Complet",
    "partial": "Partiel",
    "failed": "Échec",
    "storage_failed": "Échec de stockage",
}


def render():
    st.set_page_config(page_title="Career Intelligence", page_icon=svg("compass"), layout="wide")
    with st.sidebar:
        st.image(svg("compass", dark=st.context.theme.type == "dark"), width=32)
        st.subheader("Career Intelligence")
    st.sidebar.caption("Votre espace de recherche d'emploi")
    path = os.environ.get("CAREER_DASHBOARD_CONFIG")
    if not path:
        st.error("Lancez le dashboard avec une configuration sélectionnée dans le terminal.")
        return
    try:
        loaded = load_configuration(path)
    except ConfigurationError:
        st.error("La configuration locale est invalide ou inaccessible.")
        return
    # No session/global profile, cached resource or browser-configurable filesystem path.
    if st.session_state.pop("open_profile_results", False):
        st.session_state.update(
            navigation="opportunities",
            opportunity_view="profile",
            opportunity_search="",
            opportunity_company="",
            opportunity_availability=None,
            page_number=1,
        )
    view = st.sidebar.radio(
        "Espace",
        ["assistant", "opportunities", "profile"],
        format_func={
            "assistant": "Ma recherche",
            "opportunities": "Offres",
            "profile": "Profil avancé",
        }.get,
        key="navigation",
    )
    st.sidebar.caption("Clair / sombre : menu ⋮ → thème.")
    st.sidebar.divider()
    if view == "profile":
        render_profile(path, enabled=os.environ.get("CAREER_DASHBOARD_EDIT_PROFILE") == "1")
        return
    if view == "assistant":
        render_assistant(path, enabled=os.environ.get("CAREER_DASHBOARD_EDIT_PROFILE") == "1")
        return
    heading("Opportunités à explorer", "search")
    st.caption("Les préférences orientent le tri. Les informations incertaines restent visibles.")
    search = st.text_input(
        "Poste, entreprise ou lieu",
        max_chars=120,
        placeholder="Ex. research engineer Paris",
        key="opportunity_search",
        icon=":material/search:",
    )
    decision = st.radio(
        "Vue des offres",
        list(VIEWS),
        horizontal=True,
        format_func=VIEWS.get,
        key="opportunity_view",
    )
    with st.sidebar.expander("Filtres de consultation"):
        search_mode = st.selectbox(
            "Mode de recherche",
            ["words", "phrase"],
            key="opportunity_search_mode",
            format_func=lambda value: "Tous les mots" if value == "words" else "Phrase littérale",
        )
        st.caption("Mots : ordre libre, accents ignorés, dans le titre, l'entreprise et le lieu.")
        company = st.text_input("Entreprise exacte", max_chars=120, key="opportunity_company")
        availability = st.selectbox(
            "Présence à la source",
            [None, *AVAILABILITY],
            key="opportunity_availability",
            format_func=lambda v: AVAILABILITY.get(v, "Toutes les situations"),
        )
        size = st.selectbox("Offres par page", [10, 20, 50], index=1)
    signature = (search, search_mode, company, decision, availability, size)
    if st.session_state.get("query_signature") != signature:
        st.session_state["page_number"] = 1
        st.session_state["query_signature"] = signature
    number = int(
        st.sidebar.number_input("Page", min_value=1, max_value=10000, step=1, key="page_number")
    )
    query = OpportunityQuery(
        search=search,
        search_mode=search_mode,
        company=company,
        decision=None if decision == "all" else decision,
        availability=availability,
        page_size=size,
        page=number,
        order="discovery",
    )
    try:
        page = opportunities(loaded, query)
        counts = page.scope_decisions
        st.metric("Offres à explorer dans cette vue", page.total)
        with st.expander("Comprendre les résultats"):
            a, b, c = st.columns(3)
            a.metric("Correspondances", counts.get("keep", 0))
            b.metric("À vérifier", counts.get("review", 0))
            c.metric("À actualiser", counts.get("not_current", 0))
            st.caption(
                f"{sum(counts.values())} offres dans le périmètre de consultation · "
                f"{counts.get('exclude', 0)} écarts explicites · "
                f"{page.company_count} entreprise(s). "
                "Compteurs indépendants de la pagination."
            )
            st.caption(
                "Les correspondances évaluées passent d'abord, puis les offres dont le titre "
                "correspond, les mots communs avec vos postes, puis le lieu confirmé. "
                "Les autres restent accessibles. "
                "Ce tri de découverte n'est pas un score de matching ou d'éligibilité."
            )
            for code, label in (
                ("role_uncertain", "Poste non confirmé"),
                ("location_uncertain", "Lieu non confirmé"),
                ("seniority_excluded", "Niveau écarté par la politique"),
            ):
                st.text(f"{label} : {page.scope_reasons.get(code, 0)}")
        if counts.get("not_current", 0):
            st.warning(
                f"{counts['not_current']} offres n'ont pas de filtrage à jour pour votre profil. "
                "Enregistrer le profil ne lance pas ce recalcul."
            )
            if os.environ.get("CAREER_DASHBOARD_EDIT_PROFILE") == "1":
                if st.button("Actualiser mes résultats", icon=":material/refresh:", type="primary"):
                    try:
                        refilter_snapshot(read_snapshot(path), enabled=True)
                        st.rerun()
                    except ProfileEditError:
                        st.error("L'actualisation n'a pas abouti. Le profil reste enregistré.")
            else:
                st.info("L'actualisation nécessite un espace privé lancé avec --edit-profile.")
        if not page.items:
            st.info(
                "Aucune offre dans cette vue. Consultez les cas à vérifier, "
                "actualisez les résultats "
                "si nécessaire, ou ajustez les filtres de consultation."
            )
        else:
            listing, body = st.columns([1, 2], gap="large")
            with listing:
                st.subheader("Résultats")
                names = {
                    item.job_id: option_label(
                        f"{item.title} · {item.company} · {item.location or 'Lieu inconnu'} "
                        f"· {DECISIONS[item.decision]}"
                    )
                    for item in page.items
                }
                with st.container(
                    height=min(520, max(160, len(page.items) * 48 + 50)), border=True
                ):
                    selected = st.radio(
                        "Choisir une offre",
                        list(names),
                        format_func=names.get,
                        key="selected_offer",
                    )
                st.caption(
                    f"Page {page.page} · {len(page.items)} offres affichées sur {page.total}"
                )
            with body:
                # List, counts, detail and bindings come from the same read-only snapshot.
                item = next((item for item in page.items if item.job_id == selected), None)
                if item is None:
                    st.info("L'offre a changé depuis cette sélection. Rechargez la recherche.")
                else:
                    left, right = st.container(), st.container()
                    with left:
                        st.text(item.title)
                        st.text(f"{item.company} · {item.location or 'Lieu non renseigné'}")
                        st.text(DECISIONS[item.decision])
                        if item.title_word_overlap and item.decision != "keep":
                            st.caption(
                                "Des mots du poste recherché figurent dans ce titre ; "
                                "sens à vérifier."
                            )
                        st.text(AVAILABILITY[item.availability])
                        if item.application_url:
                            st.link_button("Consulter l'offre officielle", item.application_url)
                        with st.container(height=360, border=True):
                            if item.description is None:
                                st.text("Description non renseignée")
                            elif item.description_view.origin == "source_markup":
                                st.caption("Titres, listes et gras de la source · texte conservé")
                                for block in item.description_view.blocks:
                                    st.markdown(block_markdown(block), unsafe_allow_html=False)
                            else:
                                st.text(item.description)
                        with st.expander("Texte original enregistré"):
                            st.text(
                                item.description
                                if item.description is not None
                                else "Description non renseignée"
                            )
                        if item.description_truncated:
                            st.caption(
                                "Aperçu limité aux 100 000 premiers caractères "
                                "de la description enregistrée."
                            )
                    with right:
                        if not item.application_url:
                            st.caption("Lien officiel non renseigné ou non affichable en sécurité.")
                        st.subheader("Explications du filtrage")
                        if item.decision == "not_current":
                            st.info(
                                "Aucun filtrage actuel enregistré pour ce profil "
                                "et cette révision. "
                                "Utilisez l'action d'actualisation au-dessus des résultats."
                            )
                        for reason in item.reasons:
                            st.text(REASONS.get(reason.code, "Information de filtrage à vérifier."))
                            if reason.evidence is not None:
                                st.text(f"Source : {reason.evidence}")
                            if reason.preference is not None:
                                st.text(f"Préférence : {reason.preference}")
                        st.caption(
                            "Filtrage déterministe uniquement. Les analyses d'éligibilité, "
                            "de matching et le suivi seront intégrés dans les prochains jalons."
                        )
                        with st.expander("Historique de l'observation"):
                            st.text(f"Première observation : {item.first_seen}")
                            st.text(
                                f"Dernière observation : {item.last_seen} "
                                f"· Révision {item.revision}"
                            )
        with st.expander("État et fraîcheur des sources", expanded=not page.items):
            if not page.sources:
                st.info("Aucun compte rendu de source enregistré.")
            for source in page.sources:
                st.text(f"{source.source_key} · {source.scope_key} — {STATUS[source.status]}")
                st.text(
                    f"Dernier compte rendu : {source.completed_at or 'Date inconnue'} · "
                    f"Dernier complet : {source.last_complete_at or 'Inconnu'}"
                )
                if source.run_status != "finished":
                    st.caption(
                        "Le cycle de collecte n'est pas marqué terminé ; "
                        "aucune récupération n'est exécutée ici."
                    )
            if page.source_count > len(page.sources):
                st.caption(
                    f"{len(page.sources)} sources affichées sur {page.source_count} ; "
                    "limite de consultation : 100."
                )
            st.caption(
                "Un échec de collecte ne signifie pas la fermeture d'une offre. "
                "La collecte reste une action explicite dans le terminal pour ce jalon."
            )
    except (OpportunityReadError, ValueError, TypeError):
        st.error(
            "Les offres sont indisponibles ou incohérentes. "
            "Vérifiez la base/configuration depuis le terminal. Aucune modification effectuée."
        )


if __name__ == "__main__":
    render()
