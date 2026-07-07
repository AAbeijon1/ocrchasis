/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        panel: '#1a1a2e',
        surface: '#16213e',
        border: '#2a2a4a',
        'ok-bright': '#00ff41',
        'ng-bright': '#ff0040',
        dragon: {
          bg: '#181616',
          surface: '#1D1C19',
          panel: '#12120f',
          border: '#282727',
          border2: '#393836',
          fg: '#c5c9c5',
          fg2: '#c8c093',
          red: '#c4746e',
          red2: '#e46876',
          green: '#87a987',
          green2: '#8a9a7b',
          yellow: '#c4b28a',
          yellow2: '#e6c384',
          blue: '#8ba4b0',
          blue2: '#7fb4ca',
          aqua: '#8ea4a2',
          purple: '#a292a3',
          violet: '#8992a7',
          gray: '#a6a69c',
          gray2: '#7a8382',
          gray3: '#625e5a',
          orange: '#b6927b',
          input: '#0d0c0c',
        },
      },
      fontFamily: {
        mono: ['"JetBrains Mono"', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
}
