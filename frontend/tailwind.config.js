/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}", // <-- Tells Tailwind to style these files
  ],
  theme: {
    extend: {},
  },
  plugins: [],
}