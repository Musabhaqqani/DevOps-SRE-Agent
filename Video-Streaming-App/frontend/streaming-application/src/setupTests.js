import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

// RTL doesn't unmount between tests unless `test.globals` is enabled in
// vite.config.js (it isn't) — without this, renders from earlier tests in
// the same file stay in the DOM and later `getByText` queries see
// duplicates from every prior render, not just the current one.
afterEach(() => {
  cleanup();
});
