import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "astro/config";

// A GitHub *project* page: everything hangs from /local-delegate/, never from the domain root.
// The pages keep the public URLs they already had (services.html, servicios.html).
export default defineConfig({
  site: "https://zahirinatzuke.github.io",
  base: "/local-delegate",
  output: "static",
  build: { format: "file" },
  devToolbar: { enabled: false },
  vite: { plugins: [tailwindcss()] },
});
