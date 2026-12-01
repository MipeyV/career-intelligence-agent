"""Optional read-only local interface; all data access belongs to application services."""

import os

import streamlit as st

from career_intelligence.config import load_configuration
from career_intelligence.shared.description import block_markdown
from career_intelligence.shared.opportunities import OpportunityQuery, OpportunityReadError
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.ui.profile import render_profile
from career_intelligence.workflows.opportunities import opportunities

DECISIONS = {
    "keep": "À explorer",
    "review": "À vérifier",
    "exclude": "Écart explicite",
    "not_current": "Filtrage absent ou périmé",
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


def option_label(value):
    # Widget options are previews; source facts below use plain text without Markdown.
    return value.translate(str.maketrans({"[": "［", "]": "］", "<": "‹", ">": "›", "!": "！"}))[
        :240
    ]


def render():
    st.set_page_config(page_title="Career Intelligence", page_icon="◈", layout="wide")
    st.title("Votre prochaine étape")
    st.caption("CAREER INTELLIGENCE · Votre recherche d'emploi · Espace local")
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
    view = st.sidebar.selectbox(
        "Espace",
        ["opportunities", "profile"],
        format_func=lambda value: (
            "Opportunités" if value == "opportunities" else "Profil et recherche"
        ),
        key="navigation",
    )
    if view == "profile":
        render_profile(path, enabled=os.environ.get("CAREER_DASHBOARD_EDIT_PROFILE") == "1")
        return
    enabled = sum(
        source.enabled for company in loaded.watchlist.companies for source in company.sources
    )
    st.sidebar.header("Affiner les opportunités")
    search = st.sidebar.text_input("Poste, entreprise ou lieu", max_chars=120)
    search_mode = st.sidebar.selectbox(
        "Mode de recherche",
        ["words", "phrase"],
        key="opportunity_search_mode",
        format_func=lambda value: "Tous les mots" if value == "words" else "Phrase littérale",
    )
    st.sidebar.caption(
        "Mode mots : ordre libre, accents ignorés. Poste, entreprise et lieu. Sans modèle IA."
    )
    company = st.sidebar.text_input("Entreprise exacte", max_chars=120)
    decision = st.sidebar.selectbox(
        "Filtrage du profil",
        [None, *DECISIONS],
        format_func=lambda v: DECISIONS.get(v, "Tous les résultats"),
    )
    availability = st.sidebar.selectbox(
        "Présence à la source",
        [None, *AVAILABILITY],
        format_func=lambda v: AVAILABILITY.get(v, "Toutes les situations"),
    )
    size = st.sidebar.selectbox("Offres par page", [10, 20, 50], index=1)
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
        decision=decision,
        availability=availability,
        page_size=size,
        page=number,
    )
    try:
        page = opportunities(loaded, query)
        a, b, c = st.columns(3)
        a.metric("Offres dans cette recherche", page.total)
        b.metric(
            "À explorer / à vérifier",
            page.decisions.get("keep", 0) + page.decisions.get("review", 0),
        )
        c.metric("Sources activées dans la configuration", enabled)
        st.caption(
            "Compteurs sur toute la recherche, indépendants de la pagination. "
            "Données de la base sélectionnée ; une base peut contenir des fixtures."
        )
        if not page.items:
            st.info("Aucune offre sur cette page. Ajustez les filtres ou revenez à la page 1.")
        else:
            listing, body = st.columns([1, 2], gap="large")
            with listing:
                st.subheader("Opportunités enregistrées")
                names = {
                    item.job_id: option_label(f"{item.title} · {item.company}")
                    for item in page.items
                }
                with st.container(
                    height=min(520, max(160, len(page.items) * 48 + 50)), border=True
                ):
                    selected = st.radio("Choisir une offre", list(names), format_func=names.get)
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
                        st.subheader("Détail de l'offre")
                        st.text(item.title)
                        st.text(f"{item.company} · {item.location or 'Lieu non renseigné'}")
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
                        st.subheader("Repères")
                        st.text(AVAILABILITY[item.availability])
                        st.text(DECISIONS[item.decision])
                        st.text(f"Première observation : {item.first_seen}")
                        st.text(
                            f"Dernière observation : {item.last_seen} · Révision {item.revision}"
                        )
                        if not item.application_url:
                            st.caption("Lien officiel non renseigné ou non affichable en sécurité.")
                        st.subheader("Explications du filtrage")
                        if item.decision == "not_current":
                            st.info(
                                "Aucun filtrage actuel enregistré pour ce profil "
                                "et cette révision. "
                                "Lancez jobs refilter explicitement depuis le terminal."
                            )
                        for reason in item.reasons:
                            st.text(reason.code.replace("_", " "))
                            if reason.evidence is not None:
                                st.text(f"Source : {reason.evidence}")
                            if reason.preference is not None:
                                st.text(f"Préférence : {reason.preference}")
                        st.caption(
                            "Filtrage déterministe uniquement. Les analyses d'éligibilité, "
                            "de matching et le suivi seront intégrés dans les prochains jalons."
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
