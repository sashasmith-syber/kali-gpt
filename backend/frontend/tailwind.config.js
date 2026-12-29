/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ['class'],
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        background: 'hsl(0 0% 4%)',
        foreground: 'hsl(0 0% 98%)',
        card: 'hsl(0 0% 7%)',
        border: 'hsl(0 0% 18%)',
        muted: 'hsl(0 0% 62%)',
        acid: {
          DEFAULT: 'hsl(100 100% 55%)',
          dim: 'hsl(100 70% 40%)',
        },
        reaper: {
          DEFAULT: 'hsl(348 100% 55%)',
        },
        cyber: {
          DEFAULT: 'hsl(200 100% 55%)',
        },
      },
      fontFamily: {
        sans: ['Inter', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'Consolas', 'monospace'],
      },
      boxShadow: {
        'glow-acid': '0 0 20px hsl(100 100% 55% / 0.22)',
        'glow-reaper': '0 0 20px hsl(348 100% 55% / 0.22)',
      },
    },
  },
  plugins: [],
}
