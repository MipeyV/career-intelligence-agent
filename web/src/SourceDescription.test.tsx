import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SourceDescription } from "./SourceDescription";
import type { OpportunityView } from "./contracts";
import { sourceLink } from "./Opportunities";

describe("untrusted source presentation", () => {
  it("keeps Unicode code-point emphasis and literal markup without execution", () => {
    const text = "🧪 Python <script>alert(1)</script>";
    const job: Pick<OpportunityView, "description" | "description_view"> = {
      description: null,
      description_view: {
        origin: "source_markup",
        blocks: [{ kind: "paragraph", text, bold: [[2, 8]], ordinal: null }],
      },
    };
    const { container } = render(<SourceDescription job={job} />);
    expect(container.querySelector("strong")).toHaveTextContent("Python");
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toBe(text);
  });
  it("preserves source list ordinals and unknown descriptions", () => {
    const job: Pick<OpportunityView, "description" | "description_view"> = {
      description: null,
      description_view: {
        origin: "source_markup",
        blocks: [{ kind: "numbered", text: "Original", bold: [], ordinal: 4 }],
      },
    };
    const { container, rerender } = render(<SourceDescription job={job} />);
    expect(container.querySelector("ol")).toHaveAttribute("start", "4");
    rerender(
      <SourceDescription job={{ description: null, description_view: null }} />,
    );
    expect(screen.getByText("Description non communiquée.")).toBeVisible();
  });
  it.each([
    "javascript:alert(1)",
    "http://example.invalid",
    "https://secret@example.invalid",
    "https://example.invalid/ x",
    "https://example.invalid/\\x",
  ])("does not activate unsafe links: %s", (value) => {
    expect(sourceLink(value)).toBeNull();
  });
  it("preserves identifying HTTPS queries exactly", () => {
    const value = "https://example.invalid/apply?gh_jid=123&source=a%2Bb";
    expect(sourceLink(value)).toBe(value);
  });
});
