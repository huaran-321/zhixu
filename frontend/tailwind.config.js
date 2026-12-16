/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,ts,js}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#F2F3FF',
          100: '#E6E8FF',
          200: '#CFD3FF',
          300: '#AFB4FF',
          400: '#8F92FA',
          500: '#7175F0',
          600: '#5A5BDD',
          700: '#4A48BE',
          800: '#3E3D9B',
          900: '#35357C',
        },
        ink: {
          50: '#F8FAFC',
          100: '#F1F5F9',
          200: '#E7EBF1',
          300: '#CBD5E1',
          400: '#94A3B8',
          500: '#64748B',
          600: '#475569',
          700: '#334155',
          800: '#1E293B',
          900: '#0F172A',
        },
        canvas: '#F6F7FB',
      },
      fontFamily: {
        sans: [
          'Inter',
          'system-ui',
          '-apple-system',
          'Segoe UI',
          'Microsoft YaHei',
          'PingFang SC',
          'sans-serif',
        ],
      },
      boxShadow: {
        soft: '0 1px 2px rgba(16,24,40,0.04), 0 8px 24px -12px rgba(16,24,40,0.12)',
        lift: '0 12px 32px -12px rgba(78,84,200,0.28)',
        glow: '0 0 0 4px rgba(113,117,240,0.12)',
      },
      borderRadius: {
        '2.5xl': '1.25rem',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'fade-in': {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        'blink': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.15' },
        },
        'float-slow': {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-10px)' },
        },
      },
      animation: {
        'fade-up': 'fade-up .3s cubic-bezier(.2,.7,.3,1) both',
        'fade-in': 'fade-in .25s ease-out both',
        blink: 'blink 1s steps(2) infinite',
        'float-slow': 'float-slow 7s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
