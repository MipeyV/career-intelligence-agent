import { Link, useOutletContext } from "react-router";
import type { Capabilities } from "./contracts";
import { defaultQuery, readOpportunities } from "./api";
import { useRead } from "./use-read";
import { Icon, type IconName } from "./Icon";
import { Loading, ReadProblem } from "./App";

const summary = (signal: AbortSignal) =>
  readOpportunities({ ...defaultQuery, decision: "all" }, signal);

export function PageHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="page-heading">
      <p className="eyebrow">{eyebrow}</p>
      <h1>{title}</h1>
      <p>{description}</p>
    </div>
  );
}

export function Overview() {
  const capabilities = useOutletContext<Capabilities>();
  const result = useRead(summary);
  return (
    <div className="page">
      <PageHeading
        eyebrow="VOTRE RECHERCHE, AU MÊME ENDROIT"
        title="Une vue claire pour avancer."
        description="Explorez vos pistes, comprenez les correspondances et gardez le cap sur votre prochaine étape."
      />
      <section className="welcome-card">
        <div>
          <span className="tag">Votre point de départ</span>
          <h2>Commençons par les bonnes opportunités.</h2>
          <p>
            Le catalogue et vos critères déclarés sont accessibles ici. Le suivi
            des démarches et la préparation seront raccordés progressivement.
          </p>
          <Link className="button primary" to="/opportunities">
            Explorer les opportunités
          </Link>
        </div>
        <div className="welcome-symbol" aria-hidden="true">
          <Icon name="jobs" />
        </div>
      </section>
      <div className="section-heading">
        <h2>Votre catalogue</h2>
        <span>Tous les états de source</span>
      </div>
      {result.kind === "ready" ? (
        <div className="metric-grid">
          <Link className="metric-card" to="/opportunities">
            <Icon name="jobs" />
            <strong>{result.data.total}</strong>
            <span>Offres enregistrées</span>
          </Link>
          <Link className="metric-card" to="/opportunities">
            <Icon name="search" />
            <strong>
              {(result.data.scope_decisions.keep ?? 0) +
                (result.data.scope_decisions.review ?? 0)}
            </strong>
            <span>À explorer, incertaines incluses</span>
          </Link>
          <Link className="metric-card" to="/settings">
            <Icon name="settings" />
            <strong>{result.data.source_count}</strong>
            <span>Sources avec une observation</span>
          </Link>
        </div>
      ) : result.kind === "error" ? (
        <ReadProblem status={result.status} code={result.code} />
      ) : (
        <Loading />
      )}
      <div className="overview-grid">
        <section className="panel">
          <div className="panel-heading">
            <Icon name="profile" />
            <h2>Votre cap actuel</h2>
          </div>
          <p className="muted">
            Préférences déclarées de votre profil courant.
          </p>
          <div className="tags">
            {capabilities.preferences.target_roles.map((role) => (
              <span className="tag" key={role}>
                {role}
              </span>
            ))}
          </div>
          <p className="preference-line">
            {capabilities.preferences.locations.length
              ? capabilities.preferences.locations.join(" · ")
              : "Aucun lieu préféré déclaré"}
          </p>
          <Link className="text-link" to="/profile">
            Consulter mon profil
          </Link>
        </section>
        <section className="panel">
          <div className="panel-heading">
            <Icon name="applications" />
            <h2>Vos démarches</h2>
          </div>
          <p className="muted">
            Le suivi des candidatures n’est pas encore disponible dans cet
            espace.
          </p>
          <p>
            Vos entretiens, prochaines actions et échéances apparaîtront ici
            lorsqu’ils pourront être enregistrés.
          </p>
          <Link className="text-link" to="/applications">
            Découvrir cet espace
          </Link>
        </section>
      </div>
      <div className="notice">
        <Icon name="profile" />
        <p>
          <strong>Un espace qui se construit avec vous.</strong> Aucun parcours
          d’accueil terminé n’est enregistré pour le moment.
        </p>
      </div>
    </div>
  );
}

export function Profile() {
  const { preferences: prefs, search_editing } =
    useOutletContext<Capabilities>();
  const rows = [
    { title: "Postes recherchés", values: prefs.target_roles },
    { title: "Lieux préférés", values: prefs.locations },
    { title: "Niveaux souhaités", values: prefs.desired_levels },
  ];
  return (
    <div className="page">
      <PageHeading
        eyebrow="MON PROFIL"
        title="Vos préférences, lisiblement."
        description="Ces informations proviennent du profil validé de votre espace local."
      />
      <section className="panel profile-panel">
        <div className="panel-heading">
          <Icon name="profile" />
          <h2>Préférences déclarées</h2>
        </div>
        <dl>
          {rows.map((row) => (
            <div className="profile-row" key={row.title}>
              <dt>{row.title}</dt>
              <dd>
                {row.values.length ? (
                  <div className="tags">
                    {row.values.map((value) => (
                      <span className="tag" key={value}>
                        {value}
                      </span>
                    ))}
                  </div>
                ) : (
                  "Aucune préférence déclarée"
                )}
              </dd>
            </div>
          ))}
          <div className="profile-row">
            <dt>Disponibilité déclarée</dt>
            <dd>{prefs.availability ?? "Non renseignée"}</dd>
          </div>
        </dl>
        <p className="muted">
          Les dates conservent leur précision déclarée. Cette vue n’ajoute ni
          qualification acquise ni droit au travail.
        </p>
      </section>
      <div className="notice">
        <Icon name="settings" />
        <p>
          {search_editing ? (
            <>
              Les rôles, lieux et niveaux souhaités sont modifiables avec aperçu
              et confirmation dans le{" "}
              <Link className="text-link" to="/copilot">
                Copilote
              </Link>
              . Les autres faits du profil restent préservés.
            </>
          ) : (
            "La modification des critères doit être activée au lancement de l’espace."
          )}
        </p>
      </div>
    </div>
  );
}

export function Settings() {
  const { sources, search_editing } = useOutletContext<Capabilities>();
  const observations = useRead(summary);
  return (
    <div className="page">
      <PageHeading
        eyebrow="PARAMÈTRES & SOURCES"
        title="Savoir d’où viennent vos pistes."
        description="Un connecteur disponible, une source activée et une collecte observée sont des états distincts."
      />
      <section className="panel">
        <div className="panel-heading">
          <Icon name="settings" />
          <h2>Votre espace local</h2>
        </div>
        <div className="settings-facts">
          <div>
            <strong>
              {search_editing
                ? "Critères modifiables sur confirmation"
                : "Lecture seule"}
            </strong>
            <span>La navigation ne lance ni collecte ni analyse.</span>
          </div>
          <div>
            <strong>Thème clair ou sombre</strong>
            <span>Le menu de thème change uniquement l’affichage.</span>
          </div>
        </div>
      </section>
      <section className="panel source-panel">
        <div className="section-heading">
          <h2>Sources configurées</h2>
          <span>{sources.length} dans la configuration</span>
        </div>
        <p className="muted">
          Une source désactivée ne constitue pas une couverture de ses offres.
        </p>
        {sources.length ? (
          <div className="source-rows">
            {sources.map((source, index) => (
              <div className="source-row" key={`${source.company}-${index}`}>
                <div>
                  <strong>{source.company}</strong>
                  <span>{source.provider}</span>
                </div>
                <span className="tag">
                  {source.supported
                    ? "Connecteur disponible"
                    : "Connecteur indisponible"}
                </span>
                <span className={`tag ${source.enabled ? "accent" : "quiet"}`}>
                  {source.enabled ? "Activée" : "Désactivée"}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p>Aucune source configurée.</p>
        )}
      </section>
      <section className="panel">
        <h2>Observations de collecte</h2>
        {observations.kind === "ready" ? (
          <>
            <p className="muted">
              {observations.data.source_count} source(s) avec un compte rendu
              enregistré, indépendamment de leur activation actuelle.
            </p>
            {observations.data.sources.map((source, index) => (
              <div className="observation" key={index}>
                <span className="tag">
                  {source.status === "complete"
                    ? "Snapshot complet"
                    : source.status === "partial"
                      ? "Snapshot partiel"
                      : "Échec observé"}
                </span>
                <p>
                  Dernier snapshot complet :{" "}
                  {source.last_complete_at ?? "Inconnu"}
                </p>
                <p className="muted">
                  Compte rendu : {source.completed_at ?? "Date inconnue"}
                </p>
              </div>
            ))}
            {observations.data.source_count === 0 && (
              <p>
                Aucune collecte observée. La couverture réelle reste inconnue.
              </p>
            )}
            <p className="muted">
              Une observation partielle ou en échec ne prouve pas le retrait
              d’une offre.
            </p>
          </>
        ) : observations.kind === "error" ? (
          <ReadProblem status={observations.status} code={observations.code} />
        ) : (
          <Loading />
        )}
      </section>
    </div>
  );
}

const placeholders: Record<
  string,
  { icon: IconName; title: string; description: string; detail: string }
> = {
  copilot: {
    icon: "copilot",
    title: "Un espace pour faire le point.",
    description: "Le nouveau Career Copilot n’est pas encore raccordé.",
    detail:
      "La conversation lexicale avec propositions corrigibles reste disponible dans l’interface précédente. La compréhension sémantique n’est pas encore validée.",
  },
  applications: {
    icon: "applications",
    title: "Vos démarches, étape par étape.",
    description: "Le suivi des candidatures n’est pas encore disponible.",
    detail:
      "Vous pourrez y consigner manuellement vos démarches, notes et rendez-vous. Aucune candidature n’est envoyée depuis cet espace.",
  },
  roadmap: {
    icon: "roadmap",
    title: "Préparer la suite avec méthode.",
    description: "La roadmap de préparation n’est pas encore disponible.",
    detail:
      "Les objectifs, tâches et préparations d’entretien seront ajoutés progressivement. Aucune progression fictive n’est affichée.",
  },
  missing: {
    icon: "overview",
    title: "Cette page n’est pas disponible.",
    description: "Retrouvez votre recherche depuis les espaces de navigation.",
    detail: "Le catalogue d’opportunités reste accessible depuis votre espace.",
  },
};
export function Unavailable({ kind }: { kind: string }) {
  const item = placeholders[kind] ?? placeholders.missing;
  return (
    <div className="page">
      <PageHeading
        eyebrow="VOTRE ESPACE CARRIÈRE"
        title={item.title}
        description={item.description}
      />
      <section className="empty-state unavailable">
        <Icon name={item.icon} />
        <h2>Un parcours à venir</h2>
        <p>{item.detail}</p>
        <Link className="button primary" to="/opportunities">
          Explorer les opportunités
        </Link>
      </section>
    </div>
  );
}
