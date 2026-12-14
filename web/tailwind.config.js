/** @type {import('tailwindcss').Config} */
const v = (n) => `rgb(var(--${n}) / <alpha-value>)`;
// glass tokens: the theme decides how see-through each layer is (--surface-a etc.)
const g = (n) => `rgb(var(--${n}) / calc(<alpha-value> * var(--${n}-a, 1)))`;
export default {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Inter Variable"', "Inter", "system-ui", "-apple-system", '"Segoe UI"', "sans-serif"],
      },
      colors: {
        page: v("page"),
        surface: g("surface"),
        sunken: g("sunken"),
        line: g("line"),
        ink: v("ink"),
        muted: v("muted"),
        subtle: v("subtle"),
        accent: { DEFAULT: v("accent"), fg: v("accent-fg"), soft: v("accent-soft") },
        pos: { DEFAULT: v("pos"), soft: v("pos-soft") },
        neg: { DEFAULT: v("neg"), soft: v("neg-soft") },
        warn: { DEFAULT: v("warn"), soft: v("warn-soft") },
      },
      borderRadius: { card: "18px", ctl: "10px" },
      fontSize: {
        "2xs": ["11px", "16px"],
        xs: ["12px", "16px"],
        sm: ["13px", "20px"],
        base: ["14px", "22px"],
        md: ["16px", "24px"],
        lg: ["18px", "26px"],
        xl: ["22px", "28px"],
        "2xl": ["28px", "34px"],
        "3xl": ["36px", "40px"],
        hero: ["52px", "56px"],
      },
      boxShadow: {
        card: "var(--shadow-card)",
        raised: "var(--shadow-raised)",
        pop: "var(--shadow-pop)",
        glow: "0 0 0 1px rgb(var(--accent) / 0.35), 0 0 24px -4px rgb(var(--accent) / 0.55)",
      },
      transitionTimingFunction: { out: "cubic-bezier(.2,.8,.2,1)" },
    },
  },
  plugins: [],
};
