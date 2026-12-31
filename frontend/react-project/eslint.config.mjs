// ESLint 10 flat config for the web app, close to Create React App's old "react-app" and
// "react-app/jest" presets (eslint-config-react-app 6): the same rules at the same levels, minus
// those of eslint-plugin-react, eslint-plugin-jsx-a11y and eslint-plugin-import, which don't
// support ESLint 10 yet. TypeScript files use the typescript-eslint versions of the rules that
// have one, as react-app did.
//
//   npx eslint src
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["dist/", "e2e/", "node_modules/", ".check/"] },
  {
    files: ["**/*.{js,jsx,ts,tsx}"],
    languageOptions: {
      parser: tseslint.parser,
      ecmaVersion: "latest",
      sourceType: "module",
      parserOptions: { ecmaFeatures: { jsx: true } },
      globals: { ...globals.browser, ...globals.es2021 },
    },
    linterOptions: {
      // The code has eslint-disable comments for rules of the old preset that aren't here.
      reportUnusedDisableDirectives: "off",
    },
    plugins: {
      "@typescript-eslint": tseslint.plugin,
      "react-hooks": reactHooks,
    },
    rules: {
      // eslint-config-react-app: possible errors and best practices (all "warn" there).
      "array-callback-return": "warn",
      "default-case": ["warn", { commentPattern: "^no default$" }],
      "dot-location": ["warn", "property"],
      eqeqeq: ["warn", "smart"],
      "new-parens": "warn",
      "no-array-constructor": "warn",
      "no-caller": "warn",
      "no-cond-assign": ["warn", "except-parens"],
      "no-const-assign": "warn",
      "no-control-regex": "warn",
      "no-delete-var": "warn",
      "no-dupe-args": "warn",
      "no-dupe-class-members": "warn",
      "no-dupe-keys": "warn",
      "no-duplicate-case": "warn",
      "no-empty-character-class": "warn",
      "no-empty-pattern": "warn",
      "no-eval": "warn",
      "no-ex-assign": "warn",
      "no-extend-native": "warn",
      "no-extra-bind": "warn",
      "no-extra-label": "warn",
      "no-fallthrough": "warn",
      "no-func-assign": "warn",
      "no-implied-eval": "warn",
      "no-invalid-regexp": "warn",
      "no-iterator": "warn",
      "no-label-var": "warn",
      "no-labels": ["warn", { allowLoop: true, allowSwitch: false }],
      "no-lone-blocks": "warn",
      "no-loop-func": "warn",
      "no-mixed-operators": [
        "warn",
        {
          groups: [
            ["&", "|", "^", "~", "<<", ">>", ">>>"],
            ["==", "!=", "===", "!==", ">", ">=", "<", "<="],
            ["&&", "||"],
            ["in", "instanceof"],
          ],
          allowSamePrecedence: false,
        },
      ],
      "no-multi-str": "warn",
      "no-global-assign": "warn",
      "no-unsafe-negation": "warn",
      "no-new-func": "warn",
      "no-object-constructor": "warn",
      "no-new-native-nonconstructor": "warn",
      "no-octal": "warn",
      "no-octal-escape": "warn",
      "no-redeclare": "warn",
      "no-regex-spaces": "warn",
      "no-restricted-syntax": ["warn", "WithStatement"],
      "no-script-url": "warn",
      "no-self-assign": "warn",
      "no-self-compare": "warn",
      "no-sequences": "warn",
      "no-shadow-restricted-names": "warn",
      "no-sparse-arrays": "warn",
      "no-template-curly-in-string": "warn",
      "no-this-before-super": "warn",
      "no-throw-literal": "warn",
      "no-undef": "error",
      "no-unreachable": "warn",
      "no-unused-expressions": ["error", { allowShortCircuit: true, allowTernary: true, allowTaggedTemplates: true }],
      "no-unused-labels": "warn",
      "no-unused-vars": ["warn", { args: "none", caughtErrors: "none", ignoreRestSiblings: true }],
      "no-use-before-define": ["warn", { functions: false, classes: false, variables: false }],
      "no-useless-computed-key": "warn",
      "no-useless-concat": "warn",
      "no-useless-constructor": "warn",
      "no-useless-escape": "warn",
      "no-useless-rename": ["warn", { ignoreDestructuring: false, ignoreImport: false, ignoreExport: false }],
      "no-with": "warn",
      "no-whitespace-before-property": "warn",
      "require-yield": "warn",
      "rest-spread-spacing": ["warn", "never"],
      strict: ["warn", "never"],
      "unicode-bom": ["warn", "never"],
      "use-isnan": "warn",
      "valid-typeof": "warn",
      "no-restricted-properties": [
        "error",
        { object: "require", property: "ensure", message: "Please use import() instead." },
        { object: "System", property: "import", message: "Please use import() instead." },
      ],
      "getter-return": "warn",
      "no-restricted-globals": ["error", ...confusingBrowserGlobals()],

      // eslint-plugin-react-hooks: the two rules react-app had. Version 7's "recommended" set
      // adds the React Compiler rules, which this React 17 code isn't written for.
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
    },
  },
  {
    // TypeScript: the compiler checks undefined names and redeclarations; typescript-eslint's
    // versions replace the core rules that misread types (react-app's TypeScript override).
    files: ["**/*.{ts,tsx}"],
    rules: {
      "default-case": "off",
      "no-dupe-class-members": "off",
      "no-undef": "off",
      "@typescript-eslint/consistent-type-assertions": "warn",
      "no-array-constructor": "off",
      "@typescript-eslint/no-array-constructor": "warn",
      "no-redeclare": "off",
      "@typescript-eslint/no-redeclare": "warn",
      "no-use-before-define": "off",
      "@typescript-eslint/no-use-before-define": [
        "warn",
        { functions: false, classes: false, variables: false, typedefs: false },
      ],
      "no-unused-expressions": "off",
      "@typescript-eslint/no-unused-expressions": [
        "error",
        { allowShortCircuit: true, allowTernary: true, allowTaggedTemplates: true },
      ],
      "no-unused-vars": "off",
      "@typescript-eslint/no-unused-vars": ["warn", { args: "none", caughtErrors: "none", ignoreRestSiblings: true }],
      "no-useless-constructor": "off",
      "@typescript-eslint/no-useless-constructor": "warn",
    },
  },
  {
    // react-app/jest: test files run with Vitest's globals (describe, test, expect, vi).
    files: ["src/**/*.test.{ts,tsx}", "src/setupTests.ts", "src/smoke/**", "src/utils/tests/**"],
    languageOptions: { globals: { ...globals.vitest, ...globals.node } },
  },
);

/** The browser globals that react-app forbids using without window. (confusing-browser-globals). */
function confusingBrowserGlobals() {
  return [
    "addEventListener", "blur", "close", "closed", "confirm", "defaultStatus", "defaultstatus", "event",
    "external", "find", "focus", "frameElement", "frames", "history", "innerHeight", "innerWidth", "length",
    "location", "locationbar", "menubar", "moveBy", "moveTo", "name", "onblur", "onerror", "onfocus",
    "onload", "onresize", "onunload", "open", "opener", "opera", "outerHeight", "outerWidth", "pageXOffset",
    "pageYOffset", "parent", "print", "removeEventListener", "resizeBy", "resizeTo", "screen", "screenLeft",
    "screenTop", "screenX", "screenY", "scroll", "scrollbars", "scrollBy", "scrollTo", "scrollX", "scrollY",
    "self", "status", "statusbar", "stop", "toolbar", "top",
  ];
}
