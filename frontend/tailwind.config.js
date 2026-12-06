// frontend/tailwind.config.js
// GoWell MY design tokens: "Rain & Paper" (Phase 2 design package, docs 02-04).
// Motion keys (duration / easing) mirror motion/system.ts and the --motion-* properties in globals.css.
// New tokens live under the `gw` namespace so older keys can be retired without collisions.
/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./pages/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}",
    "./contexts/**/*.{js,ts,jsx,tsx}",
    "./lib/**/*.{js,ts,jsx,tsx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        // UI and body: Source Sans 3 (self-hosted by next/font) with system CJK fallbacks.
        sans: ['var(--font-sans)', '"Source Sans 3"', 'system-ui', '-apple-system', 'Segoe UI',
          'PingFang SC', 'Microsoft YaHei', 'Noto Sans SC', 'sans-serif'],
        // Display only, 28px and above: Cormorant Garamond with serif CJK fallbacks.
        display: ['var(--font-display)', 'Cormorant Garamond', 'Georgia', 'Songti SC', 'SimSun',
          'Noto Serif SC', 'serif'],
      },
      colors: {
        gw: {
          canvas: '#EEF1E8',      // bamboo white: app canvas
          paper: '#F3EFE6',       // old paper: documents only
          rice: '#FAFAF6',        // soft surfaces
          plate: '#F5F7F4',       // solid veil fallback / inner plate
          mist: '#DCE7E8',        // rain mist: info fills, "you" plate
          stone: '#C9CEC7',       // hairline borders
          sagemist: '#C8D2C6',    // selected tint
          sage: '#7F9580',        // decorative only
          decision: '#56705A',    // deep sage: user-decision marker
          sand: '#B89F84',        // decorative only
          sandink: '#7A6148',     // estimate provenance text
          bark: '#57483F',        // paper shadow tint
          misty: '#9DB2C7',       // veil tint, wordmark on ink
          rain: '#4A6E75',        // primary action, links
          'rain-deep': '#3B5A60', // hover, focus ring
          ink: '#2C4147',         // text, header band
          'ink-soft': '#4D5F63',  // secondary text
          muted: '#5E6E6F',       // metadata only
          inkblue: '#4A5C73',     // info text
          forest: '#2A4226',      // footer band
          control: '#7D8A86',     // input/pill borders (3:1 non-text)
          // Aqua Splash accent (final polish, 2026-12-06). Non-text and decorative only: the
          // current-page underline on the ink header, the selected-pill halo and the hero status
          // dot. It is 1.6:1 on the light canvas, so it never carries text or a focus ring there.
          aqua: '#75CFC9',
          'aqua-soft': '#CDEDEA',
          'pass-fg': '#3F6B4E', 'pass-bg': '#E2ECE3',
          'incomplete-fg': '#7A5A14', 'incomplete-bg': '#F3E9D2',
          'block-fg': '#9B3B32', 'block-bg': '#F4E1DC',
          'info-fg': '#3F5670', 'info-bg': '#E3E9EF',
        },
        // Legacy keys kept for any remaining callers.
        primary: { DEFAULT: '#4A6E75', light: '#9DB2C7', dark: '#3B5A60', lighter: '#DCE7E8' },
        white: '#FFFFFF',
        black: '#000000',
      },
      borderRadius: {
        paper: '2px',
        control: '8px',
        surface: '14px',
        veil: '24px',
      },
      boxShadow: {
        'elev-1': '0 1px 2px rgb(44 65 71 / 0.06)',
        paper: '0 1px 0 rgb(87 72 63 / 0.05), 0 18px 40px -28px rgb(87 72 63 / 0.35)',
        veil: '0 24px 48px -24px rgb(44 65 71 / 0.30)',
        press: 'inset 0 1px 2px rgb(44 65 71 / 0.12)',
      },
      fontSize: {
        caption: ['13px', { lineHeight: '18px' }],
        'body-s': ['14px', { lineHeight: '22px' }],
        body: ['16px', { lineHeight: '26px' }],
        'body-l': ['18px', { lineHeight: '30px' }],
        h3: ['18px', { lineHeight: '26px' }],
        h2: ['22px', { lineHeight: '30px' }],
        h1: ['28px', { lineHeight: '36px' }],
        'display-m': ['32px', { lineHeight: '38px' }],
        // Phase 5: a step between in-app headings (display-m) and page titles (display-l),
        // for homepage sections; and a display size for step and feature titles.
        'display-section': ['clamp(34px, 1.6rem + 1.7vw, 48px)', { lineHeight: '1.06', letterSpacing: '-0.008em' }],
        'display-step': ['clamp(26px, 1.4rem + 0.5vw, 30px)', { lineHeight: '1.15' }],
        lead: ['clamp(17px, 1rem + 0.25vw, 19px)', { lineHeight: '1.65' }],
        'display-l': ['clamp(36px, 2rem + 2vw, 52px)', { lineHeight: '1.08' }],
        'display-xl': ['clamp(46px, 2.4rem + 3.8vw, 76px)', { lineHeight: '1.02', letterSpacing: '-0.015em' }],
      },
      transitionTimingFunction: {
        standard: 'cubic-bezier(0.25, 0.1, 0.25, 1)',
        enter: 'cubic-bezier(0.2, 0.9, 0.2, 1)',
        settle: 'cubic-bezier(0.32, 0.72, 0, 1)',
        exit: 'cubic-bezier(0.4, 0, 1, 1)',
      },
      transitionDuration: {
        instant: '100ms', quick: '160ms', base: '240ms', gentle: '320ms', page: '420ms',
      },
      keyframes: {
        'gw-dot': { '0%, 100%': { opacity: '0.35' }, '50%': { opacity: '1' } },
        'gw-rise': { from: { opacity: '0.01', transform: 'translate3d(0, 8px, 0)' }, to: { opacity: '1', transform: 'none' } },
        'gw-settle': { '0%': { boxShadow: '0 0 0 0 rgb(86 112 90 / 0.35)' }, '100%': { boxShadow: '0 0 0 10px rgb(86 112 90 / 0)' } },
        'gw-fade': { from: { opacity: '0' }, to: { opacity: '1' } },
      },
      animation: {
        'gw-dot': 'gw-dot 1.6s ease-in-out infinite',
        'gw-rise': 'gw-rise 240ms cubic-bezier(0.2, 0.9, 0.2, 1) both',
        'gw-fade': 'gw-fade 240ms cubic-bezier(0.25, 0.1, 0.25, 1) both',
        'gw-settle': 'gw-settle 640ms cubic-bezier(0.2, 0.9, 0.2, 1) 1',
      },
      typography: () => ({
        gw: {
          css: {
            '--tw-prose-body': '#2C4147',
            '--tw-prose-headings': '#2C4147',
            '--tw-prose-bold': '#2C4147',
            '--tw-prose-links': '#4A6E75',
            '--tw-prose-bullets': '#7D8A86',
            '--tw-prose-counters': '#4D5F63',
            '--tw-prose-quotes': '#4D5F63',
            '--tw-prose-code': '#2C4147',
            '--tw-prose-hr': '#C9CEC7',
          },
        },
      }),
    },
  },
  plugins: [require('@tailwindcss/typography')],
};
