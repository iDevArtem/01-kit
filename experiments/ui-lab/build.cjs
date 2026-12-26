// Run with node experiments/ui-lab/build.cjs. Add --blend for the separate Index × Petal study.
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');
// --silk renders the full standalone catalogue using the actual UI package.
const silk = process.argv.includes('--silk');
const blend = process.argv.includes('--blend');
const root = path.resolve(__dirname, '../..');
const modules = path.join(root, 'apps/web/node_modules');
const web = createRequire(path.join(root, 'apps/web/package.json'));
const vite = web.resolve('vite', { paths: [web.resolve('vitest')] });
const { buildSync } = createRequire(vite)('esbuild');
const read = file => fs.readFileSync(file, 'utf8');
const { outputFiles } = buildSync({
  entryPoints: [path.join(__dirname, silk ? 'silk/page.jsx' : 'lab.jsx')], nodePaths: [modules],
  alias: { '@': path.join(root, 'apps/web') },
  bundle: true, write: false, minify: true, target: 'es2022', jsx: 'automatic',
  define: { 'process.env.NODE_ENV': '"production"' },
});
const fonts = Object.entries({
  latin: 'U+0000-00FF,U+2000-206F,U+20AC,U+2190-21FF',
  cyrillic: 'U+0400-045F,U+0490-0491,U+2116',
}).map(([set, range]) => {
  const file = path.join(modules, '@fontsource-variable/inter/files/inter-' + set + '-wght-normal.woff2');
  return `@font-face{font-family:Inter;src:url(data:font/woff2;base64,${fs.readFileSync(file).toString('base64')}) format('woff2');font-weight:100 900;unicode-range:${range}}`;
}).join('');
const licenses = ['react', 'react-dom', 'lucide-react', '@fontsource-variable/inter']
  .map(name => read(path.join(modules, name, 'LICENSE'))).join('\n');
async function styles() {
  if (!silk) return read(path.join(__dirname, 'style.css')) + (blend ? read(path.join(__dirname, 'blend.css')) : '');
  const base = path.join(root, 'apps/web');
  const css = await web('postcss')([web('@tailwindcss/postcss')({ base, optimize: true })]).process(`
    @import "tailwindcss" source(none);
    @import "@zeroone-delivery/design-tokens/tokens.css";
    @import "@zeroone-delivery/design-tokens/tailwind.css";
    @source "../../packages/ui/src";
  `, {from: path.join(base, 'silk.css')});
  return css.css + '\n' + read(path.join(__dirname, 'silk/theme.css')) + '\n' + read(path.join(__dirname, 'silk/catalog.css'));
}

styles().then(css => {
  const html = `<!doctype html><html lang="ru" data-series="${silk ? 'silk' : blend ? 'blend' : 'original'}"><head><meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>01.delivery — UI Lab${silk ? ' · Silk' : blend ? ' · Index × Petal' : ''}</title><link rel="icon" href="data:,">
  <style>${fonts}\n${css}</style></head>
  <body><div id="lab"></div><script>${outputFiles[0].text.replaceAll('</script', '<\\/script')}</script>
  <!-- ${licenses.replaceAll('--', '—')} --></body></html>`;
  const file = path.join(root, '.local/ui-lab', silk ? 'silk.html' : blend ? 'blend.html' : 'index.html');
  fs.mkdirSync(path.dirname(file), {recursive:true});
  fs.writeFileSync(file, html);
  console.log(file, Buffer.byteLength(html), 'bytes');
}).catch(error => { console.error(error); process.exitCode = 1; });
