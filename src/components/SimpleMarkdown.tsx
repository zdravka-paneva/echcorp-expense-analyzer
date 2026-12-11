// Minimal, safe Markdown renderer for assistant answers: **bold**, headings, bullet/numbered lists and pipe tables.
// Builds React elements only (no innerHTML), so model output can never inject HTML.
import type { ReactNode } from "react";

function inline(text: string, key: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={`${key}-${i}`}>{part.slice(2, -2)}</strong>
    ) : (
      part
    ),
  );
}

const cells = (row: string) => row.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

export default function SimpleMarkdown({ text }: { text: string }) {
  const lines = text.replace(/\r/g, "").split("\n");
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const t = line.trim();
    if (!t) {
      i++;
      continue;
    }
    // Table: header row + separator row
    if (t.startsWith("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      const head = cells(t);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(cells(lines[i++]));
      out.push(
        <div key={`t${i}`} className="my-1 overflow-x-auto">
          <table className="min-w-full border-collapse text-xs">
            <thead>
              <tr>
                {head.map((h, j) => (
                  <th key={j} className="border-b border-slate-300 px-2 py-1 text-left font-semibold">
                    {inline(h, `h${i}${j}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, ri) => (
                <tr key={ri} className="border-b border-slate-200 last:border-0">
                  {r.map((c, ci) => (
                    <td key={ci} className="px-2 py-1 align-top">
                      {inline(c, `c${i}${ri}${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    // Lists
    if (/^([-*]|\d+\.)\s+/.test(t)) {
      const ordered = /^\d+\./.test(t);
      const items: string[] = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        const indent = /^\s{2,}/.test(lines[i]);
        const content = lines[i].trim().replace(/^([-*]|\d+\.)\s+/, "");
        items.push(indent ? `  ${content}` : content);
        i++;
      }
      const L = ordered ? "ol" : "ul";
      out.push(
        <L key={`l${i}`} className={`my-1 pl-5 ${ordered ? "list-decimal" : "list-disc"}`}>
          {items.map((it, j) => (
            <li key={j} className={it.startsWith("  ") ? "ml-3 list-[circle]" : ""}>
              {inline(it.trim(), `li${i}${j}`)}
            </li>
          ))}
        </L>,
      );
      continue;
    }
    const heading = t.match(/^#{1,6}\s+(.*)$/);
    out.push(
      <p key={`p${i}`} className={heading ? "mt-1 font-semibold" : "my-0.5"}>
        {inline(heading ? heading[1] : t, `p${i}`)}
      </p>,
    );
    i++;
  }
  return <div className="flex flex-col">{out}</div>;
}
