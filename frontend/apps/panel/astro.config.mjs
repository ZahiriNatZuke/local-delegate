import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "astro/config";

// The daemon serves the result: `index.html` at `/` and every other file at `/panel/<name>`, with
// the hash of its content in the name. The output is versioned inside the Python package, so nobody
// needs Node to install local-delegate.
export default defineConfig({
  output: "static",
  outDir: "../../../src/local_delegate/resources/panel",
  build: { assets: "panel", format: "file", inlineStylesheets: "never" },
  devToolbar: { enabled: false },
  vite: {
    plugins: [tailwindcss()],
    // The page's content policy allows no `data:` and no inline script or style.
    build: { assetsInlineLimit: 0 },
  },
});
