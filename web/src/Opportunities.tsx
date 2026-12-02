import { useCallback, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import type { OpportunitiesView, OpportunityView } from "./contracts";
import { defaultQuery, readOpportunities, type BrowseQuery } from "./api";
import { useRead } from "./use-read";
import { Icon } from "./Icon";
import { Loading, ReadProblem, useMobile } from "./App";
import { PageHeading } from "./WorkspacePages";
import { SourceDescription } from "./SourceDescription";

export const decisions = {
  keep: "Correspondance de recherche",
  review: "À vérifier",
  exclude: "Hors critères de recherche",
  not_current: "Filtrage à actualiser",
};
const presence = {
  listed: "Présente à la source",
  uncertain: "Présence à confirmer",
  removed_from_source: "Signalée retirée",
};
const tabs: { value: BrowseQuery["decision"]; label: string }[] = [
  { value: "profile", label: "À explorer" },
  { value: "keep", label: "Correspondances" },
  { value: "review", label: "À vérifier" },
  { value: "exclude", label: "Écartées" },
  { value: "not_current", label: "À actualiser" },
  { value: "all", label: "Toutes" },
];
const reasons: Record<string, string> = {
  role_match: "Le poste correspond au lexique configuré.",
  role_uncertain: "Le poste reste à vérifier par rapport aux rôles recherchés.",
  location_match: "Le lieu correspond aux préférences déclarées.",
  location_uncertain: "La compatibilité du lieu reste à vérifier.",
  seniority_excluded:
    "Un niveau écarté par les critères a été trouvé dans le titre.",
};

function count(page: OpportunitiesView, decision: BrowseQuery["decision"]) {
  if (decision === "profile")
    return (
      (page.scope_decisions.keep ?? 0) + (page.scope_decisions.review ?? 0)
    );
  if (decision === "all")
    return Object.values(page.scope_decisions).reduce(
      (sum, value) => sum + value,
      0,
    );
  return page.scope_decisions[decision] ?? 0;
}

export function sourceLink(value: string | null): string | null {
  if (
    !value ||
    /[\s\\]/.test(value) ||
    Array.from(value).some(
      (char) => char.codePointAt(0)! < 32 || char.codePointAt(0) === 127,
    )
  )
    return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password
      ? value
      : null;
  } catch {
    return null;
  }
}

function observed(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date inconnue"
    : new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium" }).format(date);
}

function JobDetail({ job }: { job: OpportunityView }) {
  const link = sourceLink(job.application_url);
  return (
    <article className="job-detail">
      <div className="detail-top">
        <span className="company-mark" aria-hidden="true">
          {Array.from(job.company)[0]}
        </span>
        <div>
          <p className="company-name">{job.company}</p>
          <h2>{job.title}</h2>
          <p className="muted">{job.location ?? "Localisation non précisée"}</p>
        </div>
      </div>
      <div className="tags">
        <span className={`tag decision-${job.decision}`}>
          {decisions[job.decision]}
        </span>
        <span className="tag quiet">{presence[job.availability]}</span>
      </div>
      <p className="detail-observation">
        Observée le {observed(job.last_seen)} · Révision {job.revision}
      </p>
      {link && (
        <a
          className="button primary source-link"
          href={link}
          target="_blank"
          rel="noopener noreferrer"
        >
          Voir sur le site source
        </a>
      )}
      <section className="fit-explanation">
        <h3>Pourquoi cette piste apparaît</h3>
        {job.decision === "not_current" ? (
          <p>
            Les critères enregistrés pour cette offre ne sont plus actuels.
            Aucun résultat de correspondance actuel n’est établi.
          </p>
        ) : (
          <ul>
            {job.reasons.map((reason, index) => (
              <li key={index}>
                {reasons[reason.code] ?? "Critère de recherche enregistré."}
                {reason.evidence && (
                  <span className="evidence">{reason.evidence}</span>
                )}
              </li>
            ))}
          </ul>
        )}
        {job.title_word_overlap && (
          <p className="muted">
            Mots communs au titre : indice lexical, sans validation du sens.
          </p>
        )}
      </section>
      <section className="description">
        <h3 className="description-title">Description de l’offre</h3>
        <SourceDescription job={job} />
        {job.description_truncated && (
          <p className="notice-text">
            Extrait borné. Consultez le site source pour la description
            complète.
          </p>
        )}
      </section>
    </article>
  );
}

export function Opportunities() {
  const [detailOpen, setDetailOpen] = useState(false);
  const [query, setQuery] = useState<BrowseQuery>(defaultQuery);
  const [search, setSearch] = useState("");
  const [company, setCompany] = useState("");
  const mobile = useMobile();
  const load = useCallback(
    (signal: AbortSignal) => readOpportunities(query, signal),
    [query],
  );
  const result = useRead(load);
  const apply = (change: Partial<BrowseQuery>) =>
    setQuery((previous) => ({
      ...previous,
      page: 1,
      selected_id: undefined,
      ...change,
    }));
  const selected =
    result.kind === "ready"
      ? (result.data.selected ??
        (!query.selected_id ? result.data.items[0] : null))
      : null;
  return (
    <div className="page opportunities-page">
      <PageHeading
        eyebrow="OPPORTUNITÉS"
        title="Les pistes qui méritent votre attention."
        description="Explorez les correspondances et les offres encore incertaines, sans les confondre."
      />
      <form
        className="search-panel"
        onSubmit={(event) => {
          event.preventDefault();
          apply({ search, company });
        }}
      >
        <div className="search-field">
          <label htmlFor="job-search">Rechercher dans les offres</label>
          <div className="input-icon">
            <Icon name="search" />
            <input
              id="job-search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              maxLength={120}
              placeholder="Intitulé, entreprise ou lieu"
            />
          </div>
        </div>
        <div className="company-field">
          <label htmlFor="job-company">Entreprise exacte</label>
          <input
            id="job-company"
            value={company}
            onChange={(event) => setCompany(event.target.value)}
            maxLength={120}
            placeholder="Toutes les entreprises"
          />
        </div>
        <button className="button primary" type="submit">
          Rechercher
        </button>
        {(query.search || query.company) && (
          <button
            className="button secondary"
            type="button"
            onClick={() => {
              setSearch("");
              setCompany("");
              apply({ search: "", company: "" });
            }}
          >
            Effacer
          </button>
        )}
      </form>
      <div className="browse-controls">
        <div
          className="decision-tabs"
          role="group"
          aria-label="Vues des offres"
        >
          {tabs.map((tab) => (
            <button
              key={tab.value}
              className={query.decision === tab.value ? "selected" : ""}
              aria-pressed={query.decision === tab.value}
              onClick={() => apply({ decision: tab.value })}
            >
              {tab.label}
              {result.kind === "ready" && (
                <span>{count(result.data, tab.value)}</span>
              )}
            </button>
          ))}
        </div>
        <div className="presence-filter">
          <label htmlFor="presence">Présence à la source</label>
          <div className="select-wrap">
            <select
              id="presence"
              value={query.availability}
              onChange={(event) =>
                apply({
                  availability: event.target
                    .value as BrowseQuery["availability"],
                })
              }
            >
              <option value="">Tous les états</option>
              <option value="listed">Présente</option>
              <option value="uncertain">À confirmer</option>
              <option value="removed_from_source">Signalée retirée</option>
            </select>
            <Icon name="chevron" />
          </div>
        </div>
      </div>
      {result.kind === "ready" ? (
        <>
          <div className="results-heading">
            <p>
              <strong>{result.data.total}</strong> résultat(s) dans cette vue
            </p>
            <span>Recherche lexicale · incertitudes conservées</span>
          </div>
          {result.data.items.length ? (
            <div className="master-detail">
              <section className="job-list" aria-label="Résultats de recherche">
                {result.data.items.map((job) => (
                  <button
                    key={job.job_id}
                    id={`job-${job.job_id}`}
                    className={`job-card ${selected?.job_id === job.job_id ? "selected" : ""}`}
                    aria-pressed={selected?.job_id === job.job_id}
                    onClick={() => {
                      setDetailOpen(true);
                      setQuery((previous) => ({
                        ...previous,
                        selected_id: job.job_id,
                      }));
                    }}
                  >
                    <span className="job-card-company">
                      <span className="company-mark" aria-hidden="true">
                        {Array.from(job.company)[0]}
                      </span>
                      {job.company}
                    </span>
                    <strong className="job-title">{job.title}</strong>
                    <span className="job-location">
                      {job.location ?? "Localisation non précisée"}
                    </span>
                    <span className={`tag decision-${job.decision}`}>
                      {decisions[job.decision]}
                    </span>
                    <span className="job-card-meta">
                      {presence[job.availability]} · {observed(job.last_seen)}
                    </span>
                  </button>
                ))}
              </section>
              {!mobile && (
                <aside className="detail-panel" aria-label="Détail de l’offre">
                  {selected ? (
                    <JobDetail job={selected} />
                  ) : (
                    <div className="empty-state">
                      <h2>Sélection à actualiser</h2>
                      <p>Cette offre n’appartient plus à la vue courante.</p>
                    </div>
                  )}
                </aside>
              )}
            </div>
          ) : (
            <section className="empty-state" role="status">
              <Icon name="search" />
              <h2>
                {query.page > 1
                  ? "Cette page ne contient plus d’offres."
                  : "Aucune offre dans cette vue."}
              </h2>
              <p>
                {query.decision === "profile" &&
                (result.data.scope_decisions.not_current ?? 0) > 0
                  ? "Des offres ont un filtrage à actualiser. Elles restent consultables dans la vue « À actualiser ». Le refiltrage explicite reste disponible dans l’interface précédente."
                  : "Essayez un intitulé plus court, une autre vue ou tous les états de source. L’absence de résultat ne prouve pas l’absence d’opportunité."}
              </p>
              {query.decision !== "all" && (
                <button
                  className="button secondary"
                  onClick={() => apply({ decision: "all" })}
                >
                  Voir toutes les offres du périmètre
                </button>
              )}
              {query.page > 1 && (
                <button className="button secondary" onClick={() => apply({})}>
                  Revenir à la première page
                </button>
              )}
            </section>
          )}
          <div className="pagination">
            <button
              className="button secondary"
              disabled={query.page <= 1}
              onClick={() =>
                setQuery((previous) => ({
                  ...previous,
                  selected_id: undefined,
                  page: previous.page - 1,
                }))
              }
            >
              Précédente
            </button>
            <span>
              Page {result.data.page} sur{" "}
              {Math.max(
                1,
                Math.ceil(result.data.total / result.data.page_size),
              )}
            </span>
            <button
              className="button secondary"
              disabled={
                query.page >= 10000 ||
                query.page * result.data.page_size >= result.data.total
              }
              onClick={() =>
                setQuery((previous) => ({
                  ...previous,
                  selected_id: undefined,
                  page: previous.page + 1,
                }))
              }
            >
              Suivante
            </button>
          </div>
        </>
      ) : result.kind === "error" ? (
        <ReadProblem status={result.status} code={result.code} />
      ) : (
        <Loading />
      )}
      {mobile && (
        <Dialog.Root open={detailOpen} onOpenChange={setDetailOpen}>
          <Dialog.Portal>
            <Dialog.Overlay className="overlay" />
            <Dialog.Content
              className="detail-sheet"
              onCloseAutoFocus={(event) => {
                event.preventDefault();
                (
                  document.getElementById(`job-${query.selected_id}`) ??
                  document.getElementById("job-search")
                )?.focus();
              }}
            >
              <div className="sheet-heading">
                <Dialog.Title>Détail de l’offre</Dialog.Title>
                <Dialog.Close asChild>
                  <button className="icon-button" aria-label="Fermer le détail">
                    <Icon name="close" />
                  </button>
                </Dialog.Close>
              </div>
              <Dialog.Description className="sr-only">
                Description et état de l’offre sélectionnée.
              </Dialog.Description>
              {result.kind === "loading" ? (
                <Loading />
              ) : selected ? (
                <JobDetail job={selected} />
              ) : (
                <p>Cette sélection n’appartient plus à la vue courante.</p>
              )}
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      )}
    </div>
  );
}
