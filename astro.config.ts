import { defineConfig } from 'astro/config'
import mdx from '@astrojs/mdx'
import sitemap from '@astrojs/sitemap'
import remarkMath from 'remark-math'
import remarkDirective from 'remark-directive'
import rehypeKatex from 'rehype-katex'
import remarkEmbeddedMedia from './src/plugins/remark-embedded-media.mjs'
import remarkContentFeatures from './src/plugins/remark-content-features.mjs'
import remarkReadingTime from './src/plugins/remark-reading-time.mjs'
import rehypeCleanup from './src/plugins/rehype-cleanup.mjs'
import rehypeImageProcessor from './src/plugins/rehype-image-processor.mjs'
import rehypeCopyCode from './src/plugins/rehype-copy-code.mjs'
import rehypeDarkImages from './src/plugins/rehype-dark-images.mjs'
import remarkTOC from './src/plugins/remark-toc.mjs'
import { themeConfig } from './src/config'
import { imageConfig } from './src/utils/image-config'
import path from 'path'

import react from '@astrojs/react'
import markdoc from '@astrojs/markdoc'

import keystatic from '@keystatic/astro'
import { unified } from '@astrojs/markdown-remark' // <-- new import

import svelte from '@astrojs/svelte'

export default defineConfig({
  site: themeConfig.site.website,
  output: 'static',
  image: {
    service: {
      entrypoint: 'astro/assets/services/sharp',
      config: imageConfig
    }
  },
  markdown: {
    shikiConfig: {
      theme: 'css-variables',
      wrap: false
    },
    processor: unified({
      remarkPlugins: [
        remarkMath,
        remarkDirective,
        remarkEmbeddedMedia,
        remarkContentFeatures,
        remarkReadingTime,
        remarkTOC
      ],
      rehypePlugins: [rehypeKatex, rehypeCleanup, rehypeDarkImages, rehypeImageProcessor, rehypeCopyCode]
    })
  },
  integrations: [
    mdx(),
    sitemap(),
    react(),
    markdoc(),
    svelte(),
    ...(process.env.NODE_ENV !== 'production' ? [keystatic()] : [])
  ],
  vite: {
    server: { hmr: false },
    resolve: { alias: { '@': path.resolve('./src') } },
    optimizeDeps: {
      include: ['lodash', 'lodash/debounce']
    }
  },
  devToolbar: { enabled: false }
})
