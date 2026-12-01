"""A bounded local search conversation with editable proposals; no model or implicit writes."""

import copy
import json

import streamlit as st

from career_intelligence.ui.icons import heading, svg
from career_intelligence.ui.labels import option_label
from career_intelligence.workflows.profile import (
    ProfileEditError,
    SearchIntentError,
    preview_profile,
    propose_search,
    read_snapshot,
    refilter_snapshot,
    save_profile,
    search_catalog,
)

ROOT = "search_conversation"
FIELDS = {"roles": "target_roles", "locations": "locations", "levels": "target_seniority"}


def render_assistant(config_path, *, enabled):
    heading("Parlons de votre recherche", "message")
    st.caption(
        "Décrivez le poste souhaité. Les critères proposés restent corrigibles avant confirmation."
    )
    try:
        snapshot = read_snapshot(config_path)
        catalog = search_catalog(snapshot.loaded.profile, snapshot.loaded.settings.filters)
    except (ProfileEditError, SearchIntentError):
        st.error("La conversation ne peut pas charger ce profil. Utilisez l'éditeur de profil.")
        return
    state = st.session_state.get(ROOT)
    if state is None or state["base"].workspace_id != snapshot.workspace_id:
        for key in list(st.session_state):
            if key.startswith("sa-"):
                del st.session_state[key]
        preferences = json.loads(snapshot.profile_json)["preferences"]
        if any(
            len(preferences[field]) > 20 or len(set(preferences[field])) != len(preferences[field])
            for field in FIELDS.values()
        ):
            st.info("Ce profil nécessite l'éditeur avancé pour préserver toutes ses entrées.")
            return
        state = dict(
            base=snapshot,
            values={name: preferences[field] for name, field in FIELDS.items()},
            messages=[],
            generation=0,
            preview=None,
            saved=False,
            show_criteria=False,
        )
        st.session_state[ROOT] = state
    conflict = (state["base"].profile_sha, state["base"].context_sha) != (
        snapshot.profile_sha,
        snapshot.context_sha,
    )
    if conflict:
        st.warning("Le profil enregistré a changé. Recommencez avant de confirmer.")
    with st.popover("Options de conversation"):
        questions = st.toggle(
            "Me proposer des questions pour préciser", key="sa-questions", value=False
        )
        reset = st.button("Nouvelle conversation", type="tertiary", icon=":material/restart_alt:")
    if reset:
        st.session_state.pop(ROOT, None)
        # Also discard widget values from this conversation, including confirmation.
        for key in list(st.session_state):
            if key.startswith("sa-"):
                del st.session_state[key]
        st.rerun()
    for role, message in state["messages"]:
        with st.chat_message(
            role,
            avatar=svg(
                "person" if role == "user" else "compass", dark=st.context.theme.type == "dark"
            ),
        ):
            st.text(message)
    with st.container():
        message = st.chat_input(
            "Ex. Je cherche un poste de ML Engineer à Paris",
            key="sa-message",
            max_chars=2000,
            disabled=conflict or len(state["messages"]) >= 12,
        )
    if message:
        try:
            proposal = propose_search(message, catalog)
            if proposal.blocked:
                reply = (
                    "Cette formulation dépasse ce que le repérage lexical peut confirmer. "
                    "Je laisse les critères inchangés : corrigez-les dans la proposition."
                )
            else:
                changed = []
                proposed = copy.deepcopy(state["values"])
                for name in FIELDS:
                    values = getattr(proposal, name)
                    if values is not None:
                        current = state["values"][name] if proposal.additive else []
                        combined = list(dict.fromkeys([*current, *values]))
                        if len(combined) > 20:
                            raise SearchIntentError("selection_limit")
                        proposed[name] = combined
                        changed.append(name)
                state["values"] = proposed
                reply = (
                    "J'ai préparé une proposition à relire ci-dessous. Elle n'est pas enregistrée."
                    if changed
                    else "Je n'ai pas reconnu de nouveau critère avec le lexique local. "
                    "Vous pouvez préciser votre message ou compléter la proposition."
                )
                if questions and not proposal.roles:
                    reply += " Quel intitulé de poste souhaitez-vous privilégier ?"
            state["messages"].extend((("user", message), ("assistant", reply)))
            state.update(
                generation=state["generation"] + 1, preview=None, saved=False, show_criteria=True
            )
            st.rerun()
        except SearchIntentError:
            st.error("Cette proposition dépasse les limites prises en charge.")
    if len(state["messages"]) >= 12:
        st.info("Limite de cette conversation atteinte. Vous pouvez confirmer ou recommencer.")
    st.caption(
        "Repérage lexical local, sans modèle : les formulations non reconnues demandent une "
        "correction. Aucun CV, diplôme, droit au travail, salaire ou date n'est déduit du message."
    )
    if not state["show_criteria"]:
        if st.button("Afficher les critères actuels", type="tertiary"):
            state["show_criteria"] = True
            st.rerun()
        if st.button("Voir les offres déjà enregistrées", icon=":material/arrow_forward:"):
            st.session_state["open_profile_results"] = True
            st.rerun()
        return
    st.subheader("Votre proposition de recherche")
    prefix = f"sa-{snapshot.workspace_id[:12]}-{state['generation']}-"
    values = {}
    for name, label in (
        ("roles", "Postes"),
        ("locations", "Lieux"),
        ("levels", "Niveaux souhaités"),
    ):
        options = list(dict.fromkeys([*getattr(catalog, name), *state["values"][name]]))
        values[name] = st.multiselect(
            label,
            options,
            default=state["values"][name],
            accept_new_options=True,
            max_selections=20,
            key=prefix + name,
            format_func=option_label,
        )
    if values != state["values"]:
        state.update(values=values, preview=None, saved=False)
    bounded = all(
        len(value) <= 120 and not any(c in value for c in "\r\n")
        for selected in values.values()
        for value in selected
    )
    if not bounded:
        st.warning("Chaque critère doit tenir sur une ligne de 120 caractères maximum.")
    if st.button("Prévisualiser ces critères", disabled=conflict or not enabled or not bounded):
        candidate = json.loads(state["base"].profile_json)
        for name, field in FIELDS.items():
            candidate["preferences"][field] = copy.deepcopy(values[name])
        try:
            state["preview"] = preview_profile(state["base"], candidate, enabled=enabled)
        except ProfileEditError:
            st.error(
                "Vérifiez les critères : au moins un poste est requis et les valeurs sont bornées."
            )
    preview = state["preview"]
    if preview is not None:
        st.caption("Critères actuels puis proposés, à relire avant enregistrement.")
        before, after = (
            json.loads(preview.snapshot.profile_json),
            json.loads(preview.candidate_json),
        )
        for field, label in (
            ("target_roles", "Postes"),
            ("locations", "Lieux"),
            ("target_seniority", "Niveaux souhaités"),
        ):
            st.text(label)
            st.text("Actuels : " + str(before["preferences"][field]))
            st.text("Proposés : " + str(after["preferences"][field]))
        if st.button("Confirmer ces critères", disabled=conflict):
            try:
                saved = save_profile(preview, confirmed=True, enabled=enabled)
                state.update(base=saved, preview=None, saved=True)
                st.rerun()
            except ProfileEditError as exc:
                if exc.code == "no_changes":
                    state.update(preview=None, saved=True)
                    st.rerun()
                st.error("Les critères n'ont pas pu être confirmés. Rechargez le profil actif.")
    if state["saved"]:
        st.success("Critères enregistrés. Vous pouvez maintenant actualiser les offres.")
    active = json.loads(state["base"].profile_json)["preferences"]
    dirty = any(values[name] != active[field] for name, field in FIELDS.items())
    if st.button(
        "Actualiser et voir les offres",
        icon=":material/arrow_forward:",
        type="primary",
        disabled=conflict or not enabled or dirty,
    ):
        try:
            refilter_snapshot(state["base"], enabled=enabled)
            st.session_state["open_profile_results"] = True
            st.rerun()
        except ProfileEditError:
            st.error("L'actualisation n'a pas abouti. Le profil enregistré est conservé.")
    st.caption("L'actualisation utilise uniquement les critères enregistrés, jamais le brouillon.")
