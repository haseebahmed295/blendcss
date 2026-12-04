import { defineConfig } from 'vitepress'

export default defineConfig({
  title: 'blendcss',
  description: 'Hardware-accelerated HTML & CSS UI framework for Blender N-Panels',
  base: '/',
  cleanUrls: true,
  lastUpdated: true,

  head: [
    ['meta', { property: 'og:image', content: '/hero.png' }],
    ['meta', { name: 'twitter:card', content: 'summary_large_image' }],
    ['meta', { name: 'twitter:image', content: '/hero.png' }],
  ],

  themeConfig: {
    siteTitle: 'blendcss',
    outline: {
      level: [2, 3],
      label: 'On this page',
    },

    nav: [
      { text: 'Tutorials', link: '/tutorials/first-panel', activeMatch: '/tutorials/' },
      { text: 'How-to Guides', link: '/how-to/vendor-and-package', activeMatch: '/how-to/' },
      { text: 'Explanation', link: '/explanation/how-blendcss-works', activeMatch: '/explanation/' },
      { text: 'Reference', link: '/reference/panel', activeMatch: '/reference/' },
    ],

    sidebar: [
      {
        text: 'Tutorials',
        collapsed: false,
        items: [
          { text: 'Build Your First Panel', link: '/tutorials/first-panel' },
          { text: 'Build an Interactive Tool Panel', link: '/tutorials/interactive-tool' },
        ],
      },
      {
        text: 'How-to Guides',
        collapsed: false,
        items: [
          { text: 'Vendor & Package blendcss', link: '/how-to/vendor-and-package' },
          { text: 'Bind Data & Operators', link: '/how-to/bind-data-and-operators' },
          { text: 'Style Panels & Sync Themes', link: '/how-to/style-and-themes' },
          { text: 'Use HTML Templates & Retained UI', link: '/how-to/html-templates-and-retained-ui' },
          { text: 'Add Icons, Fonts & Live Images', link: '/how-to/assets-icons-fonts-images' },
          { text: 'Troubleshooting', link: '/how-to/troubleshooting' },
          { text: 'Contributing to BlendCSS', link: '/how-to/contributing' },
        ],
      },
      {
        text: 'Explanation',
        collapsed: false,
        items: [
          { text: 'How blendcss Works', link: '/explanation/how-blendcss-works' },
          { text: 'Choosing an Authoring Mode', link: '/explanation/authoring-modes' },
          { text: 'CSS & GPU Rendering', link: '/explanation/css-and-rendering' },
        ],
      },
      {
        text: 'Reference',
        collapsed: false,
        items: [
          { text: 'Panel API', link: '/reference/panel' },
          { text: 'UIBuilder & Default Classes', link: '/reference/ui-builder' },
          { text: 'Bindings & Operators', link: '/reference/bindings-and-operators' },
          { text: 'UICssDocument & CSS Support', link: '/reference/css-document' },
          { text: 'Theme & Assets', link: '/reference/theme-and-assets' },
        ],
      },
    ],

    search: {
      provider: 'local',
    },

    socialLinks: [
      { icon: 'github', link: 'https://github.com/haseebahmed295/blendcss' },
    ],

    footer: {
      message: 'Released under the GNU GPL v3.0 License.',
      copyright: 'blendcss — GPU HTML & CSS UI Framework for Blender',
    },
  },
})
