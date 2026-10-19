import { defineConfig } from 'vite'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { readFileSync } from 'node:fs'


const frontendDirectory = dirname(fileURLToPath(import.meta.url))


export default defineConfig(() => {
    const jedisonLicense = readFileSync(resolve(frontendDirectory, 'node_modules/jedison/LICENSE'), 'utf8')

    return {
        esbuild: { legalComments: 'inline' },
        build: {
            outDir: resolve(frontendDirectory, '../jedminson/static/jedminson'),
            emptyOutDir: true,
            lib: {
                entry: resolve(frontendDirectory, 'src/main.js'),
                name: 'Jedminson',
                fileName: () => 'jedminson.js',
                formats: ['iife'],
            },
            rollupOptions: {
                output: {
                    banner: `/*! Jedison\n${jedisonLicense}*/`,
                    assetFileNames: (assetInfo) => assetInfo.names?.some(name => name.endsWith('.css'))
                        ? 'jedminson.css' : assetInfo.names?.[0] || 'assets/[name]-[hash][extname]',
                },
            },
        },
    }
})
