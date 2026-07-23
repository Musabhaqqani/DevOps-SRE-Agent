import { test } from "node:test";
import assert from "node:assert/strict";
import { handleUpload } from "../routes/uploadRoute.js";

// Reproduces the real incident: multer's upload.single("file") leaves
// req.file undefined when the client sends the request with no file
// attached (wrong field name, empty form, etc.) — handleUpload then reads
// req.file.path unconditionally, crashing instead of responding with a
// client error.
test("responds with 400 when no file is attached, instead of crashing", () => {
  const req = { file: undefined };
  let statusCode = null;
  let body = null;
  const res = {
    status(code) {
      statusCode = code;
      return this;
    },
    json(payload) {
      body = payload;
      return this;
    },
  };

  handleUpload(req, res);

  assert.equal(statusCode, 400);
  assert.ok(body && typeof body.error === "string");
});
