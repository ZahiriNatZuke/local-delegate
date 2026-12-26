// Runs the Astro CLI with telemetry off on every system. `VAR=1 astro build` does not work in the
// Windows shell that pnpm uses, and a helper package for one variable is not worth a dependency.
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const manifestPath = createRequire(import.meta.url).resolve("astro/package.json");
const manifest = createRequire(import.meta.url)(manifestPath);
const cli = join(dirname(manifestPath), typeof manifest.bin === "string" ? manifest.bin : manifest.bin.astro);
const run = spawnSync(process.execPath, [cli, ...process.argv.slice(2)], {
  stdio: "inherit",
  env: { ...process.env, ASTRO_TELEMETRY_DISABLED: "1" },
});
process.exit(run.status ?? 1);
