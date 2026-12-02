export type IconName =
  | "overview"
  | "copilot"
  | "jobs"
  | "applications"
  | "roadmap"
  | "profile"
  | "settings"
  | "sun"
  | "moon"
  | "menu"
  | "close"
  | "search"
  | "chevron"
  | "check";

const paths: Record<IconName, string> = {
  overview: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  copilot:
    "M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-8l-6 3v-3a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z M7 9h10 M7 13h6",
  jobs: "M4 7h16a1 1 0 0 1 1 1v11H3V8a1 1 0 0 1 1-1z M8 7V3h8v4 M3 12c6 4 12 4 18 0 M12 12v4",
  applications: "M4 4h16v16H4z M9 4v16 M15 4v16 M6 8h1 M11 12h2 M17 8h1",
  roadmap: "M5 3v18 M5 5h14l-3 4 3 4H5",
  profile: "M8 7a4 4 0 1 0 8 0 4 4 0 1 0-8 0 M4 21v-2a8 7 0 0 1 16 0v2",
  settings: "M3 6h18 M3 12h18 M3 18h18 M8 3v6 M16 9v6 M8 15v6",
  sun: "M8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1",
  moon: "M20 14A8 8 0 0 1 10 4 9 9 0 1 0 20 14z",
  menu: "M4 6h16 M4 12h16 M4 18h16",
  close: "M6 6l12 12 M6 18 18 6",
  search: "M3 10a7 7 0 1 0 14 0 7 7 0 1 0-14 0 M15 15l6 6",
  chevron: "M6 9l6 6 6-6",
  check: "M5 12l4 4L19 6",
};

export function Icon({ name }: { name: IconName }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name]} />
    </svg>
  );
}
