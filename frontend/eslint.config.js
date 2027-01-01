export default [
  {
    files: ['src/**/*.{js,jsx}'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    rules: {
      'no-restricted-globals': [
        'error',
        { name: 'localStorage', message: 'Keep application state in memory or the URL.' },
        { name: 'sessionStorage', message: 'Keep application state in memory or the URL.' },
      ],
      'no-restricted-properties': [
        'error',
        { object: 'window', property: 'localStorage', message: 'Do not persist app state in browser storage.' },
        { object: 'window', property: 'sessionStorage', message: 'Do not persist app state in browser storage.' },
        { object: 'globalThis', property: 'localStorage', message: 'Do not persist app state in browser storage.' },
        { object: 'globalThis', property: 'sessionStorage', message: 'Do not persist app state in browser storage.' },
      ],
    },
  },
];
