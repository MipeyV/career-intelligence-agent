"""Explicit private profile editing with transient drafts, preview and confirmation."""

import copy
import hashlib
import json

import streamlit as st

from career_intelligence.workflows.profile import (
    ProfileEditError,
    preview_profile,
    read_snapshot,
    refilter_snapshot,
    save_profile,
)

ROOT = "profile_editor"
LABELS = {
    "education": "Formation",
    "experience": "Expérience",
    "skills": "Compétences",
    "languages": "Langues",
    "work_authorizations": "Autorisations de travail",
    "projects": "Projets",
    "preferences": "Recherche",
    "institution": "Établissement",
    "degree": "Diplôme",
    "field": "Domaine",
    "expected_graduation": "Fin prévue (AAAA / AAAA-MM / AAAA-MM-JJ)",
    "completed": "Diplôme terminé",
    "completion_date": "Date de fin effective",
    "status_as_of": "Date de l'attestation (AAAA-MM-JJ)",
    "evidence": "Références déclarées",
    "employer": "Employeur",
    "role": "Poste",
    "start": "Début",
    "end": "Fin",
    "kind": "Type d'expérience",
    "counts_as_professional_experience": "Déclaré comme expérience professionnelle",
    "ongoing": "Activité en cours",
    "name": "Nom",
    "proficiency": "Niveau",
    "location": "Pays ou territoire",
    "status": "Statut déclaré",
    "description": "Description",
    "availability": "Disponibilité (AAAA / AAAA-MM / AAAA-MM-JJ)",
    "target_roles": "Postes recherchés",
    "target_seniority": "Niveaux recherchés",
    "maximum_experience_years": "Expérience maximale demandée (années)",
    "locations": "Lieux recherchés",
    "compensation": "Rémunération recherchée",
    "currency": "Devise (code ISO, par exemple EUR)",
    "target_annual_total": "Total annuel visé",
    "fallback_annual_total": "Seuil annuel de repli",
    "objectives": "Objectifs",
}
TEMPLATES = {
    "education": dict(
        institution="",
        degree="",
        field=None,
        expected_graduation=None,
        completed=None,
        completion_date=None,
        status_as_of=None,
        evidence=[],
    ),
    "experience": dict(
        employer="",
        role="",
        start="",
        end=None,
        kind=None,
        counts_as_professional_experience=None,
        ongoing=None,
        status_as_of=None,
        evidence=[],
    ),
    "skills": dict(name="", evidence=[]),
    "languages": dict(name="", proficiency=None, evidence=[]),
    "work_authorizations": dict(location="", status="unknown", evidence=[]),
    "projects": dict(name="", description=None, skills=None, evidence=[]),
}
NULLABLE = {
    "field",
    "expected_graduation",
    "completion_date",
    "status_as_of",
    "end",
    "proficiency",
    "description",
    "availability",
}
BOOLEANS = {"completed", "ongoing", "counts_as_professional_experience"}
NUMBERS = {"maximum_experience_years", "target_annual_total", "fallback_annual_total"}
ENUMS = {
    "kind": [None, "employment", "apprenticeship", "internship", "other"],
    "status": ["unknown", "authorized", "requires_sponsorship"],
}
ENUM_LABELS = {
    None: "Choisir / inconnu",
    "employment": "Emploi",
    "apprenticeship": "Alternance",
    "internship": "Stage",
    "other": "Autre",
    "unknown": "Inconnu",
    "authorized": "Autorisation déclarée",
    "requires_sponsorship": "Parrainage nécessaire déclaré",
}
MESSAGES = {
    "editing_disabled": "L'édition n'est pas activée pour ce lancement.",
    "protected_profile": "Ce profil est protégé. Utilisez un espace privé créé depuis le terminal.",
    "conflict": "Le profil ou sa configuration a changé. Rechargez le profil avant de confirmer.",
    "invalid_profile": "Profil invalide : vérifiez champs requis, dates, références et seuils.",
    "save_state_unknown": "La confirmation n'a pas pu être relue. Rechargez le profil actif.",
    "file_limit": "Le profil dépasse la taille prise en charge.",
    "locked": "Un autre enregistrement est en cours. Réessayez après sa fin.",
    "write_failed": "L'enregistrement a échoué. Vérifiez le profil actif avant de réessayer.",
    "refilter_failed": "Le filtrage n'a pas été actualisé. Le profil enregistré reste actif.",
    "database_unavailable": "La base d'offres n'est pas disponible pour le recalcul.",
    "refilter_limit": "La base dépasse la taille prise en charge par le recalcul du dashboard.",
}


def _bounded(value, depth=0, budget=None):
    if budget is None:
        budget = [400]
    budget[0] -= 1
    if budget[0] < 0:
        return False
    if depth > 8:
        return False
    if isinstance(value, list):
        return len(value) <= 20 and all(_bounded(item, depth + 1, budget) for item in value)
    if isinstance(value, dict):
        return all(_bounded(item, depth + 1, budget) for item in value.values())
    return not isinstance(value, str) or len(value) <= 10000


def _clear_keys():
    for key in list(st.session_state):
        if key.startswith("pe-"):
            del st.session_state[key]


def _field(value, path, prefix, actions):
    name = str(path[-1])
    label = LABELS.get(name, "Valeur")
    if isinstance(path[-1], int):
        label = {
            "target_roles": "Poste recherché",
            "target_seniority": "Niveau recherché",
            "locations": "Lieu recherché",
            "objectives": "Objectif",
            "evidence": "Référence déclarée",
            "skills": "Compétence",
        }.get(str(path[-2]), "Valeur")
    key = prefix + ".".join(map(str, path))
    if isinstance(value, dict):
        return {part: _field(item, (*path, part), prefix, actions) for part, item in value.items()}
    if isinstance(value, list) or (
        value is None and (len(path) == 1 or name in {"skills", "evidence"})
    ):
        st.caption(label)
        known = value is not None
        if value is None or len(path) == 1 or name == "skills":
            state = st.selectbox(
                label + " · informations",
                [False, True],
                index=int(known),
                format_func=lambda flag: (
                    "Renseignées (liste éventuellement vide)" if flag else "Non renseignées"
                ),
                key=key + ".known",
            )
            if not state:
                return None
        result = []
        for index, item in enumerate(value or []):
            with st.expander(f"{label} · {index + 1}", expanded=True):
                result.append(_field(item, (*path, index), prefix, actions))
                if st.button("Retirer cette entrée", key=key + f".remove{index}"):
                    actions.append((path, index))
        if len(result) < 20 and st.button("Ajouter une entrée", key=key + ".add"):
            actions.append((path, None))
        return result
    if name in BOOLEANS:
        return st.selectbox(
            label,
            [None, True, False],
            index=[None, True, False].index(value),
            format_func=lambda flag: "Inconnu" if flag is None else "Oui" if flag else "Non",
            key=key,
        )
    if name in NUMBERS:
        return st.number_input(
            label, min_value=0.0, value=None if value is None else float(value), key=key
        )
    if name in ENUMS:
        return st.selectbox(
            label, ENUMS[name], index=ENUMS[name].index(value), format_func=ENUM_LABELS.get, key=key
        )
    text = st.text_area(label, value=value or "", key=key, height=68, max_chars=10000)
    return None if name in NULLABLE and not text.strip() else text


def _show(value, level=0):
    if isinstance(value, dict):
        for name, item in value.items():
            st.text("  " * level + LABELS.get(name, name))
            _show(item, level + 1)
    elif isinstance(value, list):
        if not value:
            st.text("Liste vide déclarée")
        for index, item in enumerate(value):
            st.text(f"Entrée {index + 1}")
            _show(item, level + 1)
    else:
        st.text(
            "Non renseigné"
            if value is None
            else "Oui"
            if value is True
            else "Non"
            if value is False
            else str(value)
        )


def render_profile(config_path, *, enabled):
    st.header("Profil et recherche")
    if not enabled:
        st.info(
            "L'édition est désactivée. Lancez votre espace privé "
            "avec --edit-profile pour la rendre disponible."
        )
        return
    try:
        snapshot = read_snapshot(config_path)
        from career_intelligence.workflows.profile import editable

        editable(snapshot, enabled)
    except ProfileEditError as exc:
        st.error(MESSAGES.get(exc.code, "Le profil privé est inaccessible ou invalide."))
        return
    state = st.session_state.get(ROOT)
    if state is None or state["base"].workspace_id != snapshot.workspace_id:
        _clear_keys()
        state = {
            "base": snapshot,
            "draft": json.loads(snapshot.profile_json),
            "generation": 0,
            "preview": None,
        }
        st.session_state[ROOT] = state
    if st.session_state.pop("profile_saved", False):
        st.success(
            "Profil enregistré. Les analyses liées à un ancien profil doivent être réévaluées."
        )
    conflict = (state["base"].profile_sha, state["base"].context_sha) != (
        snapshot.profile_sha,
        snapshot.context_sha,
    )
    if conflict:
        st.warning(MESSAGES["conflict"])
    if st.button("Recharger le profil enregistré"):
        st.session_state.pop(ROOT, None)
        st.rerun()
    if not _bounded(state["draft"]):
        st.error(
            "Ce profil dépasse les limites du formulaire : 20 entrées par liste, "
            "10 000 caractères par valeur et 400 éléments. Aucune entrée n'a été tronquée."
        )
        return
    st.caption(
        "Les modifications restent dans le brouillon jusqu'à la confirmation. "
        "Dates prévues et références déclarées ne sont pas une vérification indépendante."
    )
    st.caption("Non renseigné : information inconnue. Liste vide : aucune entrée déclarée.")
    prefix = f"pe-{snapshot.workspace_id[:12]}-{state['generation']}-"
    actions = []
    draft = copy.deepcopy(state["draft"])
    for section in ["preferences", *TEMPLATES]:
        with st.expander(LABELS[section], expanded=section == "preferences"):
            draft[section] = _field(draft[section], (section,), prefix, actions)
    if actions:
        path, index = actions[0]
        candidate = copy.deepcopy(draft)
        node = candidate
        for part in path:
            node = node[part]
        if index is None:
            node.append(copy.deepcopy(TEMPLATES[path[0]]) if len(path) == 1 else "")
        else:
            node.pop(index)
        if _bounded(candidate):
            state.update(draft=candidate, generation=state["generation"] + 1, preview=None)
            st.rerun()
        st.warning("Cette entrée dépasserait la taille prise en charge par le formulaire.")
    state["draft"] = draft
    signature = hashlib.sha256(json.dumps(draft, sort_keys=True).encode()).hexdigest()
    if state.get("draft_signature") != signature:
        state["preview"] = None
        state["draft_signature"] = signature
    if st.button("Prévisualiser les modifications", disabled=conflict):
        try:
            state["preview"] = preview_profile(state["base"], draft, enabled=enabled)
        except ProfileEditError as exc:
            message = MESSAGES.get(exc.code, "Ce brouillon ne peut pas être validé.")
            if exc.sections:
                message += " Sections : " + ", ".join(
                    LABELS.get(name, "Profil") for name in exc.sections
                )
            st.error(message)
    preview = state["preview"]
    if preview is not None:
        if not preview.changed_sections:
            st.info("Aucune modification à enregistrer.")
        else:
            st.subheader("Aperçu avant enregistrement")
            before, after = (
                json.loads(preview.snapshot.profile_json),
                json.loads(preview.candidate_json),
            )
            for section in preview.changed_sections:
                with st.expander(LABELS.get(section, section), expanded=True):
                    left, right = st.columns(2)
                    with left:
                        st.caption("Actuel")
                        _show(before[section])
                    with right:
                        st.caption("Après confirmation")
                        _show(after[section])
            confirmed = st.checkbox(
                "J'ai relu ces modifications et je confirme leur enregistrement.",
                key=prefix + signature + ".confirm",
            )
            if st.button("Confirmer l'enregistrement", disabled=conflict or not confirmed):
                try:
                    save_profile(preview, confirmed=confirmed, enabled=enabled)
                    st.session_state.pop(ROOT, None)
                    st.session_state["profile_saved"] = True
                    st.rerun()
                except ProfileEditError as exc:
                    st.error(MESSAGES.get(exc.code, "Le profil n'a pas pu être enregistré."))
    st.divider()
    st.subheader("Filtrage des offres")
    st.caption(
        "Action séparée : recalcule les filtres du profil enregistré, sans modèle ni collecte. "
        "Le brouillon n'est pas utilisé."
    )
    if st.button("Actualiser le filtrage du profil enregistré", disabled=conflict):
        try:
            result = refilter_snapshot(snapshot, enabled=enabled)
            st.success(f"Filtrage actualisé pour {result['job_count']} offres.")
        except ProfileEditError as exc:
            st.error(MESSAGES.get(exc.code, "Le filtrage n'a pas été actualisé."))
