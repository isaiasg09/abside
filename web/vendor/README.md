# Libraries saved here

| File | Version | Source | License |
|---|---|---|---|
| markdown-it.js | 15.2.2, `dist/browser/markdown-it.esm.min.mjs` without its last comment line (bundles `entities`, `mdurl`, `uc.micro`, `linkify-it`, `punycode.js`) | npm `markdown-it` | MIT (`markdown-it.LICENSE.txt`, `mdurl.LICENSE.txt`, `uc.micro.LICENSE.txt`, `linkify-it.LICENSE.txt`, `punycode.js.LICENSE.txt`) and BSD-2-Clause (`entities.LICENSE.txt`) |
| codemirror.js | state 6.7.6, view 6.44.5, commands 6.11.2, language 6.13.1, lang-markdown 6.5.3, search 6.7.3, autocomplete 6.20.4, @lezer/markdown 1.8.3, @lezer/highlight 1.2.5 | npm `@codemirror/*`, `@lezer/*`, bundled once with esbuild 0.28.2 | MIT, `codemirror.LICENSE.txt` |
| three.js | 0.188.0, only the parts the galaxy uses | npm `three`, bundled once with esbuild 0.28.2 | MIT, `three.LICENSE.txt` |

To make `codemirror.js` again: in an empty folder outside this project, `npm install` the versions above, save `codemirror.entry.js.txt` there as `entry.js`, and run `npx esbuild entry.js --bundle --minify --format=esm --target=chrome120 --legal-comments=none --outfile=codemirror.js`. The editor sits in a shadow root because only there CodeMirror puts its styles in without a `<style>` tag, which the page rules block.

`three.js` is made the same way: `npm install three@0.188.0 esbuild@0.28.2`, `three.entry.js.txt` as `entry.js`, the same command with `--outfile=three.js`.
