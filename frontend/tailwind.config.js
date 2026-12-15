/** @type {import('tailwindcss').Config} */
// Colours resolve to CSS variables defined in src/styles/tokens.css, so every
// Tailwind colour utility follows the light/dark theme automatically.
const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: token("bg"), panel: token("surface"), raised: token("raised"), line: token("line"),
        mute: token("mute"), accent: token("accent"), warm: token("warn"), ok: token("ok"), bad: token("bad"),
        info: token("info"),
        slate: { 100: token("fg"), 200: token("fg"), 300: token("fg-2") },
      },
      fontFamily: { sans: ["var(--font-sans)", "system-ui", "sans-serif"], mono: ["var(--font-mono)", "ui-monospace", "monospace"] },
    },
  },
  plugins: [],
};
