import type { ReactNode } from "react";
import type { DescriptionBlock, OpportunityView } from "./contracts";

function emphasis(block: DescriptionBlock): ReactNode {
  const codepoints = Array.from(block.text);
  const parts: ReactNode[] = [];
  let end = 0;
  for (const [left, right] of block.bold ?? []) {
    parts.push(codepoints.slice(end, left).join(""));
    parts.push(
      <strong key={`${left}-${right}`}>
        {codepoints.slice(left, right).join("")}
      </strong>,
    );
    end = right;
  }
  parts.push(codepoints.slice(end).join(""));
  return parts;
}

export function SourceDescription({
  job,
}: {
  job: Pick<OpportunityView, "description" | "description_view">;
}) {
  const blocks = job.description_view?.blocks;
  if (!blocks?.length)
    return (
      <p className="source-text">
        {job.description ?? "Description non communiquée."}
      </p>
    );
  const output: ReactNode[] = [];
  for (let index = 0; index < blocks.length; index++) {
    const block = blocks[index];
    if (block.kind === "bullet" || block.kind === "numbered") {
      const items: ReactNode[] = [];
      let next = index;
      while (next < blocks.length && blocks[next].kind === block.kind) {
        const item = blocks[next];
        items.push(
          <li key={next} value={item.ordinal ?? undefined}>
            {emphasis(item)}
          </li>,
        );
        next++;
      }
      output.push(
        block.kind === "bullet" ? (
          <ul key={index}>{items}</ul>
        ) : (
          <ol key={index} start={block.ordinal ?? 1}>
            {items}
          </ol>
        ),
      );
      index = next - 1;
    } else {
      output.push(
        block.kind === "heading" ? (
          <h3 key={index}>{emphasis(block)}</h3>
        ) : (
          <p key={index}>{emphasis(block)}</p>
        ),
      );
    }
  }
  return <div className="source-text">{output}</div>;
}
