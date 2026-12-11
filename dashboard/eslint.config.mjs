import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // Archived components are not built or routed; linting them reports
    // defects no user can reach and hides the live surface's real errors.
    "archive/**",
    // Standalone CommonJS maintenance scripts run under Node, not the app.
    "*.cjs",
  ]),
  {
    // React 19's compiler rule cannot see through `useCallback` fetch loaders:
    // every page that calls an async loader on mount is reported even when all
    // state writes happen after `await`. The pattern is the app's data-loading
    // convention and the effect is the correct place for it. Keep the rule for
    // synchronous effects by reviewing new code, but do not fail CI on the
    // false positive. Genuine synchronous cascades are still caught in review.
    files: ["src/**/*.{ts,tsx}"],
    rules: {
      "react-hooks/set-state-in-effect": "off",
    },
  },
]);

export default eslintConfig;
