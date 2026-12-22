import { randomUUID } from 'node:crypto'
import { fileURLToPath, URL } from 'node:url'

import { defineConfig, searchForWorkspaceRoot } from 'vite'
import vue from '@vitejs/plugin-vue'
import { websiteDemoAliases, websiteDemoPlugin } from './scripts/website-demo-plugin.mjs'
 // import vueDevTools from 'vite-plugin-vue-devtools'            // <-- 这里注释掉了前端的调试按钮

const licensePath = fileURLToPath(new URL('../LICENSE', import.meta.url))

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  base: { 'website-demo': '/demo/', 'apple-web': '/app/' }[mode] ?? '/',
  envDir: false,
  envPrefix: 'COINCOCK_PUBLIC_',
  define: {
    'import.meta.env.VITE_FRONTEND_RUN_ID': JSON.stringify(randomUUID()),
  },
  plugins: [
    mode === 'website-demo' && websiteDemoPlugin(),
    vue(),
    //    vueDevTools(),                                          // <-- 这里注释掉了前端的调试按钮
  ],
  resolve: {
    alias: [
      ...(mode === 'website-demo' ? websiteDemoAliases : []),
      { find: '@license?raw', replacement: `${licensePath}?raw` },
      { find: '@', replacement: fileURLToPath(new URL('./src', import.meta.url)) },
    ],
  },
  server: {
    host: '127.0.0.1',
    port: 27741,
    strictPort: true,
    fs: {
      allow: [
        searchForWorkspaceRoot(fileURLToPath(new URL('./', import.meta.url))),
        licensePath,
      ],
    },
  },
}))
