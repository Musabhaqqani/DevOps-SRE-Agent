// Parses a unified diff (as produced by `git diff` / the Fixer agent) into
// a per-file, per-hunk, per-line structure a GitHub-style diff viewer can
// render directly — line numbers, add/del/context classification, and
// per-file +/- stat counts.
const HUNK_HEADER_RE = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)$/;

function stripPrefix(path) {
  return path.replace(/^[ab]\//, "");
}

export function parseUnifiedDiff(diffText) {
  if (!diffText || !diffText.trim()) return [];

  const lines = diffText.split("\n");
  const files = [];
  let currentFile = null;
  let currentHunk = null;
  let oldLine = 0;
  let newLine = 0;

  const ensureFile = () => {
    if (!currentFile) {
      currentFile = { oldPath: "", newPath: "", hunks: [], additions: 0, deletions: 0 };
      files.push(currentFile);
    }
    return currentFile;
  };

  for (const line of lines) {
    if (line.startsWith("--- ")) {
      currentFile = { oldPath: line.slice(4).trim(), newPath: "", hunks: [], additions: 0, deletions: 0 };
      files.push(currentFile);
      currentHunk = null;
      continue;
    }
    if (line.startsWith("+++ ")) {
      ensureFile().newPath = line.slice(4).trim();
      continue;
    }

    const hunkMatch = HUNK_HEADER_RE.exec(line);
    if (hunkMatch) {
      ensureFile();
      oldLine = parseInt(hunkMatch[1], 10);
      newLine = parseInt(hunkMatch[2], 10);
      currentHunk = { header: line, lines: [] };
      currentFile.hunks.push(currentHunk);
      continue;
    }

    if (!currentHunk || line.startsWith("\\")) continue; // "\ No newline at end of file"

    if (line.startsWith("+")) {
      currentHunk.lines.push({ type: "add", content: line.slice(1), oldLineNo: null, newLineNo: newLine });
      newLine += 1;
      currentFile.additions += 1;
    } else if (line.startsWith("-")) {
      currentHunk.lines.push({ type: "del", content: line.slice(1), oldLineNo: oldLine, newLineNo: null });
      oldLine += 1;
      currentFile.deletions += 1;
    } else {
      currentHunk.lines.push({
        type: "context",
        content: line.startsWith(" ") ? line.slice(1) : line,
        oldLineNo: oldLine,
        newLineNo: newLine,
      });
      oldLine += 1;
      newLine += 1;
    }
  }

  return files
    .filter((file) => file.hunks.length > 0)
    .map((file) => ({
      ...file,
      displayPath: stripPrefix(file.newPath || file.oldPath) || "unknown file",
    }));
}
