import { createRoot } from "react-dom/client";
import { App } from "./App";
import { connectSession } from "./api";
import "./styles.css";

try {
  await connectSession();
} catch {
  /* The API's safe access state is displayed by the shell. */
}
createRoot(document.getElementById("root")!).render(<App />);
