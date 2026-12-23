import js from '@eslint/js';
import hooks from 'eslint-plugin-react-hooks';
import ts from 'typescript-eslint';

export default ts.config(
  { ignores: ['dist', 'dist-offline', 'public', 'node_modules', 'scripts'] },
  js.configs.recommended,
  ...ts.configs.recommended,
  { plugins: { 'react-hooks': hooks }, rules: { ...hooks.configs.recommended.rules } },
  {
    files: ['src/features/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-syntax': ['error',
        { selector: 'Literal[value=/^#[0-9a-fA-F]{3,8}$/]', message: 'No raw hex: use tokens or lib/buckets.ts.' },
        { selector: "CallExpression[callee.name='fetch']", message: 'Use lib/api.ts.' }],
    },
  },
);
