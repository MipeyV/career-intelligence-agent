import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router";
import type { Capabilities, SearchDraft, SearchValues } from "./contracts";
import { command, ReadError } from "./api";
import { Icon } from "./Icon";
import { PageHeading } from "./WorkspacePages";

const root = "/api/v1/search/drafts";
const labels = {
  roles: "Postes recherchés",
  locations: "Lieux préférés",
  levels: "Niveaux souhaités",
};
const fields = ["roles", "locations", "levels"] as const;
type Field = (typeof fields)[number];
type Turn = { role: "user" | "assistant"; text: string };
const copy = (values: SearchValues): SearchValues => ({
  roles: [...values.roles],
  locations: [...values.locations],
  levels: [...values.levels],
});
const same = (left: SearchValues, right: SearchValues) =>
  fields.every(
    (field) => JSON.stringify(left[field]) === JSON.stringify(right[field]),
  );

function reply(draft: SearchDraft) {
  let text =
    draft.status === "blocked"
      ? "Cette formulation contient une condition, une négation ou une information personnelle que ce repérage lexical ne peut pas traiter. Les critères restent inchangés."
      : draft.status === "unrecognized"
        ? "Aucun nouveau critère reconnu dans le lexique local. Vous pouvez compléter ou corriger les critères ci-dessous."
        : "Voici une proposition de critères à relire. Elle n’est pas encore enregistrée.";
  if (draft.question)
    text +=
      draft.question === "role"
        ? " Quel poste souhaitez-vous privilégier ?"
        : draft.question === "location"
          ? " Quel lieu souhaitez-vous privilégier ?"
          : " Quel niveau recherchez-vous ?";
  return text;
}

function failureText(error: unknown) {
  if (error instanceof ReadError) {
    const messages: Partial<Record<ReadError["code"], string>> = {
      profile_conflict:
        "Le profil, la configuration ou cette proposition a changé. Recommencez depuis le profil courant avant de confirmer.",
      editing_disabled:
        "La modification des critères n’est pas activée pour cet espace.",
      invalid_criteria:
        "Vérifiez les critères : un poste au minimum, vingt valeurs distinctes par groupe et 120 caractères par valeur. La conversation est limitée à six messages.",
      proposal_expired:
        "Cette proposition a expiré ou sa capacité est atteinte. Démarrez une nouvelle recherche.",
      action_uncertain:
        "L’état de l’enregistrement est incertain. Consultez le profil courant avant de recommencer ; ne répétez pas la confirmation.",
      refilter_failed:
        "L’actualisation n’a pas abouti. Les critères sauvegardés restent conservés ; vérifiez l’état courant avant de recommencer.",
    };
    if (
      error.status === 401 ||
      (error.status === 403 && error.code !== "editing_disabled")
    )
      return "La session locale n’est plus valide. Ouvrez le dernier lien complet de lancement.";
    if (messages[error.code]) return messages[error.code]!;
  }
  return "Le résultat de l’action n’a pas pu être confirmé. Consultez le profil courant avant de recommencer. Aucune action n’est relancée automatiquement.";
}

function CriteriaField({
  field,
  selected,
  suggestions,
  disabled,
  onChange,
  text,
  setText,
}: {
  field: Field;
  selected: string[];
  suggestions: string[];
  disabled: boolean;
  onChange: (values: string[]) => void;
  text: string;
  setText: (value: string) => void;
}) {
  const add = () => {
    const value = text.trim();
    if (
      value &&
      value.length <= 120 &&
      !/[\r\n]/.test(value) &&
      !selected.includes(value) &&
      selected.length < 20
    ) {
      onChange([...selected, value]);
      setText("");
    }
  };
  return (
    <div className="criterion-field">
      <label htmlFor={`criterion-${field}`}>{labels[field]}</label>
      <div className="criterion-entry">
        <input
          id={`criterion-${field}`}
          list={`suggestions-${field}`}
          value={text}
          disabled={disabled || selected.length >= 20}
          maxLength={120}
          placeholder="Choisir ou saisir une valeur"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              add();
            }
          }}
        />
        <button
          className="button secondary"
          type="button"
          disabled={disabled || !text.trim() || selected.length >= 20}
          onClick={add}
          aria-label={`Ajouter — ${labels[field]}`}
        >
          Ajouter
        </button>
      </div>
      <datalist id={`suggestions-${field}`}>
        {suggestions
          .filter((value) => !selected.includes(value))
          .map((value) => (
            <option key={value} value={value} />
          ))}
      </datalist>
      <ul className="criteria-chips">
        {selected.map((value, index) => (
          <li key={`${value}-${index}`}>
            <span>{value}</span>
            <button
              type="button"
              disabled={disabled}
              aria-label={`Retirer ${value}`}
              onClick={() =>
                onChange(selected.filter((_, position) => position !== index))
              }
            >
              <Icon name="close" />
            </button>
          </li>
        ))}
      </ul>
      {selected.length === 0 && (
        <p className="muted">Aucune préférence déclarée.</p>
      )}
    </div>
  );
}

export function Copilot() {
  const capabilities = useOutletContext<Capabilities>();
  const navigate = useNavigate();
  const [draft, setDraft] = useState<SearchDraft | null>(null);
  const [values, setValues] = useState<SearchValues | null>(null);
  const [message, setMessage] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [questions, setQuestions] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [failed, setFailed] = useState(false);
  const [entries, setEntries] = useState<Record<Field, string>>({
    roles: "",
    locations: "",
    levels: "",
  });
  const active = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const dirty = Boolean(draft && values && !same(values, draft.values));
  const hasPendingInput = Object.values(entries).some((value) => value.trim());

  async function act(
    path: string,
    payload: unknown,
    append?: string,
    reset = false,
  ) {
    if (active.current) return;
    active.current = true;
    setBusy(true);
    setError("");
    setAccepted(false);
    try {
      const next = await command<SearchDraft>(path, payload);
      if (!mounted.current) return;
      setDraft(next);
      setValues(copy(next.values));
      setFailed(false);
      setEntries({ roles: "", locations: "", levels: "" });
      if (reset) {
        setTurns([]);
        setQuestions(false);
        setMessage("");
      }
      if (append) {
        setTurns((previous) => [
          ...previous,
          { role: "user", text: append },
          { role: "assistant", text: reply(next) },
        ]);
        setMessage("");
      }
      if (next.status === "refiltered") navigate("/opportunities");
    } catch (reason) {
      if (mounted.current) {
        setError(failureText(reason));
        setFailed(true);
      }
    } finally {
      active.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  if (!capabilities.search_editing)
    return (
      <div className="page">
        <PageHeading
          eyebrow="CAREER COPILOT"
          title="Préparer votre recherche."
          description="Le repérage lexical propose des critères que vous pouvez corriger avant confirmation."
        />
        <section className="panel">
          <h2>Modification des critères désactivée</h2>
          <p>
            L’édition doit être activée au lancement de cet espace. Le catalogue
            et le profil restent consultables.
          </p>
          <Link className="button secondary" to="/opportunities">
            Explorer les opportunités
          </Link>
        </section>
      </div>
    );

  return (
    <div className="page copilot-page">
      <PageHeading
        eyebrow="CAREER COPILOT"
        title="Parlons de votre prochaine étape."
        description="Décrivez le poste souhaité. Les critères proposés restent corrigibles avant toute confirmation."
      />
      <div className="copilot-layout">
        <section className="conversation panel">
          <div className="panel-heading">
            <Icon name="copilot" />
            <h2>Votre recherche</h2>
            <span className="tag quiet">Repérage lexical local</span>
          </div>
          <p className="muted">
            Ce dialogue ne fait pas appel à un modèle. Les formulations non
            reconnues nécessitent une correction manuelle.
          </p>
          <label className="question-toggle">
            <input
              type="checkbox"
              checked={questions}
              disabled={busy}
              onChange={(event) => setQuestions(event.target.checked)}
            />
            Me proposer des questions pour préciser
          </label>
          <div
            className="conversation-turns"
            role="log"
            aria-label="Conversation de recherche"
          >
            {turns.length === 0 && (
              <div className="conversation-intro">
                <Icon name="copilot" />
                <h3>Quel poste aimeriez-vous trouver ?</h3>
                <p>
                  Par exemple : « Je cherche un poste de ML Engineer à Paris ».
                  Vous pourrez ajuster chaque critère proposé.
                </p>
              </div>
            )}
            {turns.map((turn, index) => (
              <div className={`conversation-turn ${turn.role}`} key={index}>
                <span className="turn-icon">
                  <Icon name={turn.role === "user" ? "profile" : "copilot"} />
                </span>
                <div>
                  <strong>
                    {turn.role === "user" ? "Vous" : "Copilote local"}
                  </strong>
                  <p>{turn.text}</p>
                </div>
              </div>
            ))}
          </div>
          <form
            className="message-form"
            onSubmit={(event) => {
              event.preventDefault();
              if (!message.trim() || busy || failed || dirty || hasPendingInput)
                return;
              if (draft)
                void act(
                  `${root}/${draft.draft_id}/message`,
                  { revision: draft.revision, message, questions },
                  message,
                );
              else void act(root, { message, questions }, message);
            }}
          >
            <label htmlFor="search-message">Décrire ma recherche</label>
            <textarea
              id="search-message"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              maxLength={2000}
              rows={3}
              disabled={busy || failed || (draft?.turns ?? 0) >= 6}
              placeholder="Le poste, le lieu et le niveau que vous recherchez…"
            />
            <div className="composer-actions">
              <span className="muted">
                {draft?.turns ?? 0}/6 messages · conversation temporaire
              </span>
              <button
                className="button primary"
                disabled={
                  busy ||
                  failed ||
                  dirty ||
                  hasPendingInput ||
                  !message.trim() ||
                  (draft?.turns ?? 0) >= 6
                }
              >
                Proposer des critères
              </button>
            </div>
          </form>
          <div className="copilot-actions">
            <button
              className="button secondary"
              disabled={busy}
              onClick={() =>
                void act(
                  root,
                  { replace_id: draft?.draft_id ?? null },
                  undefined,
                  true,
                )
              }
            >
              {draft
                ? "Nouvelle recherche"
                : "Configurer les critères directement"}
            </button>
          </div>
        </section>
        <section className="criteria-column" aria-label="Critères de recherche">
          {draft && values ? (
            <>
              <div className="panel">
                <div className="panel-heading">
                  <Icon name="settings" />
                  <h2>Critères proposés</h2>
                </div>
                <p className="muted">
                  Seuls ces trois groupes peuvent changer. Le reste du profil
                  est préservé.
                </p>
                {fields.map((field) => (
                  <CriteriaField
                    key={field}
                    field={field}
                    selected={values[field]}
                    suggestions={draft.vocabulary[field]}
                    text={entries[field]}
                    setText={(text) =>
                      setEntries((previous) => ({ ...previous, [field]: text }))
                    }
                    disabled={busy || failed}
                    onChange={(selected) => {
                      setValues((previous) =>
                        previous
                          ? { ...previous, [field]: selected }
                          : previous,
                      );
                      setAccepted(false);
                    }}
                  />
                ))}
                <button
                  className="button secondary"
                  disabled={
                    busy || failed || !values.roles.length || hasPendingInput
                  }
                  onClick={() =>
                    void act(`${root}/${draft.draft_id}/preview`, {
                      revision: draft.revision,
                      values,
                    })
                  }
                >
                  Prévisualiser ces critères
                </button>
              </div>
              {draft.status === "preview" && !dirty && !hasPendingInput && (
                <section className="panel preview-panel">
                  <h2>Vérifier avant enregistrement</h2>
                  <dl>
                    {fields.map((field) => (
                      <div className="preview-row" key={field}>
                        <dt>{labels[field]}</dt>
                        <dd>
                          <span>
                            Actuels :{" "}
                            {draft.current[field].join(" · ") ||
                              "Aucune préférence"}
                          </span>
                          <strong>
                            Proposés :{" "}
                            {draft.values[field].join(" · ") ||
                              "Aucune préférence"}
                          </strong>
                        </dd>
                      </div>
                    ))}
                  </dl>
                  <label className="question-toggle">
                    <input
                      type="checkbox"
                      checked={accepted}
                      disabled={busy || failed}
                      onChange={(event) => setAccepted(event.target.checked)}
                    />
                    Je confirme ces critères de recherche
                  </label>
                  <button
                    className="button primary"
                    disabled={!accepted || busy || failed}
                    onClick={() =>
                      void act(`${root}/${draft.draft_id}/confirm`, {
                        revision: draft.revision,
                        preview_id: draft.preview_id,
                        confirmed: true,
                      })
                    }
                  >
                    Enregistrer les critères confirmés
                  </button>
                </section>
              )}
              {(dirty || hasPendingInput) && (
                <p className="notice-text">
                  Le brouillon a changé. Un nouvel aperçu est nécessaire avant
                  confirmation.
                </p>
              )}
              {draft.status === "saved" && (
                <section className="panel saved-panel" role="status">
                  <h2>Critères enregistrés</h2>
                  <p>
                    L’enregistrement n’a pas actualisé les offres. L’action
                    suivante utilise uniquement le profil sauvegardé.
                  </p>
                  <button
                    className="button primary"
                    disabled={busy || failed || dirty || hasPendingInput}
                    onClick={() =>
                      void act(`${root}/${draft.draft_id}/refilter`, {
                        revision: draft.revision,
                      })
                    }
                  >
                    Actualiser et voir les offres
                  </button>
                </section>
              )}
            </>
          ) : (
            <div className="panel criteria-placeholder">
              <Icon name="settings" />
              <h2>Vos critères apparaîtront ici</h2>
              <p>
                Une proposition reste un brouillon jusqu’à votre confirmation.
              </p>
            </div>
          )}
        </section>
      </div>
      {busy && (
        <p className="command-status" role="status">
          Action en cours…
        </p>
      )}
      {error && (
        <section className="notice command-error" role="alert">
          <div>
            <p>{error}</p>
            <Link className="text-link" to="/profile">
              Consulter le profil courant
            </Link>
          </div>
        </section>
      )}
    </div>
  );
}
