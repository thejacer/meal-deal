/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          50: '#fdf2f8',
          500: '#ec4899',
          600: '#db2777',
          700: '#be185d',
        },
        meal: {
          light: '#fef3c7',
          DEFAULT: '#f59e0b',
          dark: '#d97706',
        }
      }
    },
  },
  plugins: [],
}
