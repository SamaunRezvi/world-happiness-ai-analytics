import { Fragment } from "react";
import { CHROME } from "../theme/colors";

/**
 * Renders the constrained Markdown produced by the Phase 3 formatting
 * prompt (llm/prompts.py `build_formatting_system_prompt`): plain
 * paragraphs, **bold** spans, and pipe tables. Not a general Markdown
 * renderer -- deliberately matches the backend's export parser
 * (backend/api/export.py `_parse_markdown_blocks`) rather than pulling in
 * a Markdown library for a handful of constrained shapes.
 */
export function MarkdownView({ markdown }: { markdown: string }) {
  const blocks = parseBlocks(markdown);
  return (
    <div className="flex flex-col gap-3 text-[15px] leading-7" style={{ color: CHROME.textSecondary }}>
      {blocks.map((block, i) =>
        block.type === "paragraph" ? (
          <p key={i} className="text-justify [text-justify:inter-word]">{renderBold(block.text)}</p>
        ) : (
          <div key={i} className="overflow-x-auto">
            <table className="data-table w-full text-left text-sm">
              <thead>
                <tr>
                  {block.header.map((cell, c) => (
                    <th key={c} className="border-b px-3 py-2 font-semibold" style={{ borderColor: CHROME.border, color: CHROME.textPrimary }}>
                      {cell}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {block.rows.map((row, r) => (
                  <tr key={r}>
                    {row.map((cell, c) => (
                      <td key={c} className="border-b px-3 py-2" style={{ borderColor: CHROME.border }}>
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ),
      )}
    </div>
  );
}

type Block = { type: "paragraph"; text: string } | { type: "table"; header: string[]; rows: string[][] };

function parseBlocks(markdown: string): Block[] {
  const blocks: Block[] = [];
  const lines = (markdown ?? "").trim().split("\n");
  let paragraphLines: string[] = [];

  const flushParagraph = () => {
    if (paragraphLines.length > 0) {
      blocks.push({ type: "paragraph", text: paragraphLines.join(" ").trim() });
      paragraphLines = [];
    }
  };

  let i = 0;
  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      flushParagraph();
      i += 1;
      continue;
    }
    const headerMatch = /^#{1,6}\s+(.*)$/.exec(line);
    if (headerMatch) {
      // The Phase 3 prompt says "no headers," but the model doesn't always
      // comply (documented B5 non-determinism) -- render as bold rather
      // than showing the literal "###" characters.
      flushParagraph();
      blocks.push({ type: "paragraph", text: `**${headerMatch[1]}**` });
      i += 1;
      continue;
    }
    if (line.startsWith("|")) {
      flushParagraph();
      const tableLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        tableLines.push(lines[i].trim());
        i += 1;
      }
      const rows = tableLines.map((l) =>
        l
          .replace(/^\||\|$/g, "")
          .split("|")
          .map((c) => c.trim()),
      );
      const dataRows = rows.filter((row) => !row.every((cell) => /^[-:]*$/.test(cell)));
      if (dataRows.length > 0) {
        blocks.push({ type: "table", header: dataRows[0], rows: dataRows.slice(1) });
      }
      continue;
    }
    paragraphLines.push(line);
    i += 1;
  }
  flushParagraph();
  return blocks;
}

function renderBold(text: string) {
  const parts = text.split(/(\*\*.+?\*\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <Fragment key={i}>
          <strong style={{ color: CHROME.textPrimary, fontWeight: 600 }}>{part.slice(2, -2)}</strong>
        </Fragment>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}
