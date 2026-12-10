/**
 * ESLint configuration for the WebUI and frontend tests.
 *
 * Shared rules live in `sharedRules`; `web/boot-errors.js` keeps ES5 for
 * old WebViews, and test/config files get Node globals. Long selector
 * strings cannot be wrapped and are an accepted exception to 80 columns.
 *
 * See docs/development/frontend-style.md and
 * docs/development/repository-files.md.
 */
import js from "@eslint/js";
import prettier from "eslint-config-prettier/flat";
import jsdoc from "eslint-plugin-jsdoc";
import globals from "globals";

const sharedRules = {
  curly: ["error", "all"],
  eqeqeq: ["error", "always"],
  "no-console": ["warn", { allow: ["error", "warn"] }],
  "no-eval": "error",
  "no-implied-eval": "error",
  "no-new-func": "error",
  "no-restricted-globals": [
    "error",
    {
      name: "alert",
      message: "Use toast() from shared.js.",
    },
    {
      name: "prompt",
      message: "Use the existing dialog pattern instead of prompt().",
    },
  ],
  "no-restricted-syntax": [
    "error",
    {
      selector: "CallExpression[callee.name='fetch']",
      message: "Use api() from shared.js.",
    },
    {
      selector:
        "CallExpression[callee.object.name='document'][callee.property.name='write']",
      message: "Use DOM APIs instead of document.write().",
    },
  ],
  "no-script-url": "error",
  "no-var": "error",
  "prefer-const": "error",
};

export default [
  {
    ignores: ["node_modules/**", "site/**", "web/icons/**"],
  },
  js.configs.recommended,
  prettier,
  {
    files: ["web/**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "module",
      globals: { ...globals.browser },
    },
    plugins: { jsdoc },
    rules: {
      ...sharedRules,
      "no-unused-vars": [
        "error",
        {
          argsIgnorePattern: "^_",
          caughtErrorsIgnorePattern: "^_",
        },
      ],
      "jsdoc/check-param-names": "error",
      "jsdoc/check-tag-names": "error",
      "jsdoc/require-jsdoc": [
        "error",
        {
          publicOnly: true,
          require: {
            ArrowFunctionExpression: false,
            ClassDeclaration: false,
            FunctionDeclaration: true,
            FunctionExpression: false,
            MethodDefinition: false,
          },
        },
      ],
      "jsdoc/require-param": "error",
      "jsdoc/require-param-type": "error",
      "jsdoc/require-returns": "error",
      "jsdoc/require-returns-type": "error",
    },
  },
  {
    files: ["web/boot-errors.js"],
    languageOptions: {
      ecmaVersion: 5,
      sourceType: "script",
      globals: { ...globals.browser },
    },
    rules: {
      "no-unused-vars": [
        "error",
        {
          argsIgnorePattern: "^_",
          caughtErrorsIgnorePattern: "^_",
        },
      ],
      "no-var": "off",
      "prefer-const": "off",
    },
  },
  {
    files: ["web/shared.js"],
    rules: {
      "no-restricted-syntax": "off",
    },
  },
  {
    files: ["web/login.js"],
    rules: {
      "no-restricted-syntax": "off",
    },
  },
  {
    files: ["tests/web/**/*.js", "*.config.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "module",
      globals: { ...globals.browser, ...globals.node },
    },
    rules: {
      "no-console": "off",
      "no-restricted-globals": "off",
      "no-restricted-syntax": "off",
    },
  },
];
