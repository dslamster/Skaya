import {defineConfig} from 'vite';
import {fileURLToPath} from 'node:url';
export default defineConfig({
  server: {host: '127.0.0.1', strictPort: true, proxy: {'/api': process.env.SKAYA_DEV_BACKEND || 'http://127.0.0.1:8000'}},
  build: {rolldownOptions: {input: {
    main: fileURLToPath(new URL('./index.html', import.meta.url)),
    skydmin: fileURLToPath(new URL('./skydmin/index.html', import.meta.url)),
  }}},
});
