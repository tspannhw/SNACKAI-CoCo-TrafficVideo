/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        snowflake: {
          50: '#e6f4ff',
          100: '#b3dfff',
          200: '#80caff',
          300: '#4db5ff',
          400: '#1aa0ff',
          500: '#29B5E8',
          600: '#0d8ecf',
          700: '#0a6e9f',
          800: '#074e70',
          900: '#042e41',
        },
      },
    },
  },
  plugins: [],
}
