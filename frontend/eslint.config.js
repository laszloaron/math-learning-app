// @ts-check
import js from "@eslint/js";
import prettier from "eslint-config-prettier";
import importPlugin from "eslint-plugin-import";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

// Import rules: docs/frontend.md §4.
//   pages → features → components / lib / api. Never upwards.
//   components/ imports only components/ and lib/cn.
// Two rules of §4 are checked in review, not here: features use each other only through
// their index.ts, and only features/*/api.ts and lib/events.ts call the API client.
const layerZones = [
  {
    target: "./src/components",
    from: ["./src/features", "./src/pages", "./src/app", "./src/api"],
    message: "components/ is presentational only (frontend.md F6).",
  },
  {
    target: "./src/components",
    from: "./src/lib",
    except: ["./cn.ts"],
    message: "components/ may import only lib/cn (frontend.md §4).",
  },
  {
    target: "./src/features",
    from: "./src/pages",
    message: "features/ must not import pages/ (frontend.md §4: never upwards).",
  },
  {
    target: ["./src/lib", "./src/api"],
    from: ["./src/features", "./src/pages", "./src/components"],
    message: "lib/ and api/ are the bottom layer (frontend.md §4).",
  },
];

export default tseslint.config(
  { ignores: ["dist", "coverage", "src/api/schema.d.ts"] },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: { ecmaVersion: 2022, globals: globals.browser },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
      import: importPlugin,
    },
    settings: {
      "import/resolver": { typescript: { project: "./tsconfig.json" } },
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
      "import/no-restricted-paths": ["error", { zones: layerZones }],
      "import/no-cycle": "error",
    },
  },
  prettier,
);
