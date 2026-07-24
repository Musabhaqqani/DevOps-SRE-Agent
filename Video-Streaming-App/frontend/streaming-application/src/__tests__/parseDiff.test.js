import { describe, expect, it } from "vitest";
import { parseUnifiedDiff } from "../lib/parseDiff";

const DIFF = `--- a/routes/uploadRoute.js
+++ b/routes/uploadRoute.js
@@ -26,6 +26,9 @@ const upload = multer({ storage: storage });

 export const handleUpload = (req, res) => {
+  if (!req.file) {
+    return res.status(400).json({ error: "No file uploaded" });
+  }
   const lessonId = uuidv4();
   //The video path will be the path where the video is uploaded
   //It can be S3 or any storage, suppose you give an S3, the videoPath must be the url from the S3 bucket
`;

describe("parseUnifiedDiff", () => {
  it("returns an empty list for empty input instead of fabricating a file", () => {
    expect(parseUnifiedDiff("")).toEqual([]);
    expect(parseUnifiedDiff(null)).toEqual([]);
  });

  it("extracts the real file path with the a/ b/ prefixes stripped", () => {
    const files = parseUnifiedDiff(DIFF);
    expect(files).toHaveLength(1);
    expect(files[0].displayPath).toBe("routes/uploadRoute.js");
  });

  it("classifies every line by its real +/- prefix and counts additions/deletions", () => {
    const [file] = parseUnifiedDiff(DIFF);
    expect(file.additions).toBe(3);
    expect(file.deletions).toBe(0);

    const addedLines = file.hunks[0].lines.filter((line) => line.type === "add");
    expect(addedLines.map((line) => line.content)).toEqual([
      '  if (!req.file) {',
      '    return res.status(400).json({ error: "No file uploaded" });',
      "  }",
    ]);
  });

  it("tracks real old/new line numbers across context, add, and del lines", () => {
    const [file] = parseUnifiedDiff(DIFF);
    const lines = file.hunks[0].lines;
    // First context line (the blank line right after the hunk header) starts
    // at the hunk header's declared old/new start (26).
    expect(lines[0]).toMatchObject({ type: "context", oldLineNo: 26, newLineNo: 26 });
    // Added lines have no old line number (they don't exist in the old file).
    expect(lines[2]).toMatchObject({ type: "add", oldLineNo: null, newLineNo: 28 });
    // Line after the addition resumes the old counter but advances the new one.
    const lessonIdLine = lines.find((line) => line.content.includes("lessonId"));
    expect(lessonIdLine).toMatchObject({ type: "context", oldLineNo: 28, newLineNo: 31 });
  });

  it("handles a diff touching multiple files", () => {
    const multiFileDiff = `--- a/a.js\n+++ b/a.js\n@@ -1,1 +1,1 @@\n-old\n+new\n--- a/b.js\n+++ b/b.js\n@@ -1,1 +1,2 @@\n context\n+added\n`;
    const files = parseUnifiedDiff(multiFileDiff);
    expect(files.map((f) => f.displayPath)).toEqual(["a.js", "b.js"]);
    expect(files[0].additions).toBe(1);
    expect(files[0].deletions).toBe(1);
    expect(files[1].additions).toBe(1);
  });
});
