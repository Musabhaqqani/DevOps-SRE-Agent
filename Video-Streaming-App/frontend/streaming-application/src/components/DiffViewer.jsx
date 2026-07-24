import React from "react";
import { parseUnifiedDiff } from "../lib/parseDiff";

const ROW_CLASSES = {
  add: "bg-[#0d3321]",
  del: "bg-[#3c1618]",
  context: "",
};
const GUTTER_CLASSES = {
  add: "bg-[#0f4a26] text-[#3fb950]/70",
  del: "bg-[#5a1e20] text-[#f85149]/70",
  context: "text-[#484f58]",
};
const TEXT_CLASSES = {
  add: "text-[#7ee2a8]",
  del: "text-[#ffb3ab]",
  context: "text-[#8b949e]",
};
const PREFIX_CHAR = { add: "+", del: "-", context: " " };

// Mirrors GitHub's "Files changed" diff view: per-file header with the
// real +N/-M stat, then a two-column line-number gutter with green/red
// backgrounds for real added/removed lines — never a fabricated summary,
// always the actual parsed diff.
const DiffViewer = ({ diff }) => {
  const files = parseUnifiedDiff(diff);

  if (files.length === 0) {
    return (
      <div className="rounded-md border border-[#30363d] bg-[#0d1117] px-4 py-10 text-center text-sm text-[#8b949e]">
        No changes to display.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {files.map((file) => (
        <div key={file.displayPath} className="overflow-hidden rounded-md border border-[#30363d]">
          <div className="flex items-center justify-between gap-2 border-b border-[#30363d] bg-[#161b22] px-4 py-2">
            <span className="font-mono text-sm text-[#c9d1d9]">{file.displayPath}</span>
            <span className="font-mono text-xs">
              <span className="text-[#3fb950]">+{file.additions}</span>{" "}
              <span className="text-[#f85149]">-{file.deletions}</span>
            </span>
          </div>
          <div className="overflow-x-auto bg-[#0d1117]">
            <table className="w-full border-collapse font-mono text-xs leading-5">
              <tbody>
                {file.hunks.map((hunk, hunkIndex) => (
                  <React.Fragment key={hunkIndex}>
                    <tr>
                      <td colSpan={3} className="select-none bg-[#161b22] px-4 py-1 text-[#8b949e]">
                        {hunk.header}
                      </td>
                    </tr>
                    {hunk.lines.map((line, lineIndex) => (
                      <tr key={lineIndex} className={ROW_CLASSES[line.type]}>
                        <td
                          className={`w-10 select-none px-2 text-right align-top ${GUTTER_CLASSES[line.type]}`}
                        >
                          {line.oldLineNo ?? ""}
                        </td>
                        <td
                          className={`w-10 select-none px-2 text-right align-top ${GUTTER_CLASSES[line.type]}`}
                        >
                          {line.newLineNo ?? ""}
                        </td>
                        <td className={`whitespace-pre px-2 ${TEXT_CLASSES[line.type]}`}>
                          <span className="select-none text-[#484f58]">{PREFIX_CHAR[line.type]}</span>
                          {line.content}
                        </td>
                      </tr>
                    ))}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
};

export default DiffViewer;
