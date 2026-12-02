import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  createBrowserRouter,
  Link,
  NavLink,
  Outlet,
  RouterProvider,
  useLocation,
} from "react-router";
import * as Dialog from "@radix-ui/react-dialog";
import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { readCapabilities } from "./api";
import type { SafeError } from "./contracts";
import { useRead } from "./use-read";
import { Icon, type IconName } from "./Icon";
import { Overview, Profile, Settings, Unavailable } from "./WorkspacePages";
import { Opportunities } from "./Opportunities";
import { Copilot } from "./Copilot";

const navigation: { path: string; label: string; icon: IconName }[] = [
  { path: "/", label: "Vue d’ensemble", icon: "overview" },
  { path: "/copilot", label: "Career Copilot", icon: "copilot" },
  { path: "/opportunities", label: "Opportunités", icon: "jobs" },
  { path: "/applications", label: "Candidatures", icon: "applications" },
  { path: "/roadmap", label: "Roadmap", icon: "roadmap" },
  { path: "/profile", label: "Mon profil", icon: "profile" },
  { path: "/settings", label: "Paramètres & sources", icon: "settings" },
];

const mobileQuery = () => window.matchMedia("(max-width: 760px)");
const subscribeMobile = (callback: () => void) => {
  const media = mobileQuery();
  media.addEventListener("change", callback);
  return () => media.removeEventListener("change", callback);
};
export const useMobile = () =>
  useSyncExternalStore(
    subscribeMobile,
    () => mobileQuery().matches,
    () => false,
  );

function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 32 32" fill="none">
          <path
            d="M8 23V9h5m-5 7h8m-2-7h10v14h-5m5-7h-8"
            stroke="currentColor"
            strokeWidth="2"
          />
        </svg>
      </span>
      <span>
        Career<span className="brand-secondary">Workspace</span>
      </span>
    </div>
  );
}

function Navigation({ close }: { close?: () => void }) {
  return (
    <>
      <Brand />
      <p className="nav-caption">VOTRE ESPACE</p>
      <nav aria-label="Navigation principale">
        {navigation.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === "/"}
            onClick={close}
            title={item.label}
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
          >
            <Icon name={item.icon} />
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <span className="avatar">
          <Icon name="profile" />
        </span>
        <div>
          <strong>Espace personnel</strong>
          <span>Consultation locale</span>
        </div>
      </div>
    </>
  );
}

type Theme = "system" | "light" | "dark";
const themes: { value: Theme; label: string }[] = [
  { value: "system", label: "Système" },
  { value: "light", label: "Clair" },
  { value: "dark", label: "Sombre" },
];
function ThemeMenu() {
  const [theme, setTheme] = useState<Theme>(() => {
    try {
      const saved = localStorage.getItem("career-theme");
      return saved === "light" || saved === "dark" ? saved : "system";
    } catch {
      return "system";
    }
  });
  useEffect(() => {
    const media = matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      document.documentElement.dataset.theme =
        theme === "system" ? (media.matches ? "dark" : "light") : theme;
    };
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [theme]);
  return (
    <Dropdown.Root>
      <Dropdown.Trigger asChild>
        <button className="icon-button" aria-label="Choisir le thème">
          <Icon name={theme === "dark" ? "moon" : "sun"} />
        </button>
      </Dropdown.Trigger>
      <Dropdown.Portal>
        <Dropdown.Content className="theme-menu" align="end" sideOffset={8}>
          <Dropdown.RadioGroup
            value={theme}
            onValueChange={(value) => {
              if (value !== "system" && value !== "light" && value !== "dark")
                return;
              setTheme(value);
              try {
                localStorage.setItem("career-theme", value);
              } catch {
                /* Optional display preference only. */
              }
            }}
          >
            {themes.map((item) => (
              <Dropdown.RadioItem
                className="theme-option"
                key={item.value}
                value={item.value}
              >
                {item.label}
                <Dropdown.ItemIndicator aria-hidden="true">
                  <Icon name="check" />
                </Dropdown.ItemIndicator>
              </Dropdown.RadioItem>
            ))}
          </Dropdown.RadioGroup>
        </Dropdown.Content>
      </Dropdown.Portal>
    </Dropdown.Root>
  );
}

export function ReadProblem({
  status,
  code,
}: {
  status: number;
  code?: SafeError["code"];
}) {
  const accessDenied = status === 401 || status === 403;
  const missing = !accessDenied && code === "catalog_missing";
  return (
    <section className="empty-state" role="status">
      <Icon name="jobs" />
      <h2>
        {accessDenied
          ? "Ouvrir votre session locale"
          : missing
            ? "Aucun catalogue dans cet espace"
            : "Lecture momentanément indisponible"}
      </h2>
      <p>
        {accessDenied
          ? "Ouvrez le lien complet affiché au lancement de cet espace. Une session ancienne peut avoir expiré."
          : missing
            ? "Cette configuration ne pointe pas vers une base d’offres existante. Relancez l’application avec la configuration de l’espace contenant vos offres. Le profil reste consultable."
            : "Les données de cet espace ne sont pas accessibles pour le moment. Vous pouvez réessayer la lecture."}
      </p>
      {missing ? (
        <Link className="button secondary" to="/profile">
          Consulter le profil
        </Link>
      ) : (
        <button className="button secondary" onClick={() => location.reload()}>
          Réessayer
        </button>
      )}
    </section>
  );
}

function Layout() {
  const [menuOpen, setMenuOpen] = useState(false);
  const mobile = useMobile();
  const location = useLocation();
  const main = useRef<HTMLElement>(null);
  const capabilities = useRead(readCapabilities, location.pathname);
  const current = navigation.find((item) => item.path === location.pathname);
  useEffect(() => {
    document.title = `${current?.label ?? "Page indisponible"} · Career Workspace`;
    main.current?.focus();
  }, [location.pathname, current?.label]);
  return (
    <div className="workspace">
      <a className="skip-link" href="#main">
        Aller au contenu
      </a>
      <aside className="sidebar">
        <Navigation />
      </aside>
      <div className="workspace-body">
        <header className="topbar">
          {mobile && (
            <Dialog.Root open={menuOpen} onOpenChange={setMenuOpen}>
              <Dialog.Trigger asChild>
                <button
                  className="icon-button"
                  aria-label="Ouvrir la navigation"
                >
                  <Icon name="menu" />
                </button>
              </Dialog.Trigger>
              <Dialog.Portal>
                <Dialog.Overlay className="overlay" />
                <Dialog.Content className="mobile-navigation">
                  <Dialog.Title className="sr-only">
                    Navigation de votre espace
                  </Dialog.Title>
                  <Dialog.Description className="sr-only">
                    Les sept espaces de Career Workspace.
                  </Dialog.Description>
                  <Dialog.Close asChild>
                    <button
                      className="icon-button close-menu"
                      aria-label="Fermer la navigation"
                    >
                      <Icon name="close" />
                    </button>
                  </Dialog.Close>
                  <Navigation close={() => setMenuOpen(false)} />
                </Dialog.Content>
              </Dialog.Portal>
            </Dialog.Root>
          )}
          <div className="breadcrumb">
            Espace personnel <span>/</span>{" "}
            <strong>{current?.label ?? "Page indisponible"}</strong>
          </div>
          <div className="topbar-actions">
            <span className="read-only">
              {capabilities.kind === "ready" && capabilities.data.search_editing
                ? "Critères modifiables"
                : "Lecture seule"}
            </span>
            <ThemeMenu />
            <Link
              className="copilot-link"
              to="/copilot"
              aria-label="Ouvrir le Copilote"
            >
              <Icon name="copilot" />
              <span>Copilote</span>
            </Link>
          </div>
        </header>
        <main id="main" ref={main} tabIndex={-1}>
          {capabilities.kind === "ready" ? (
            <Outlet context={capabilities.data} />
          ) : capabilities.kind === "error" ? (
            <ReadProblem
              status={capabilities.status}
              code={capabilities.code}
            />
          ) : (
            <Loading />
          )}
        </main>
        <footer className="workspace-footer">
          Vos données restent dans l’espace choisi sur cet ordinateur.
        </footer>
      </div>
    </div>
  );
}

export function Loading() {
  return (
    <div className="loading" role="status">
      <span className="loading-line" />
      Lecture de votre espace…
    </div>
  );
}

export const routes = [
  {
    element: <Layout />,
    errorElement: <ReadProblem status={503} />,
    children: [
      { path: "/", element: <Overview /> },
      { path: "/copilot", element: <Copilot /> },
      { path: "/opportunities", element: <Opportunities /> },
      { path: "/applications", element: <Unavailable kind="applications" /> },
      { path: "/roadmap", element: <Unavailable kind="roadmap" /> },
      { path: "/profile", element: <Profile /> },
      { path: "/settings", element: <Settings /> },
      { path: "*", element: <Unavailable kind="missing" /> },
    ],
  },
];

export function App() {
  return <RouterProvider router={createBrowserRouter(routes)} />;
}
