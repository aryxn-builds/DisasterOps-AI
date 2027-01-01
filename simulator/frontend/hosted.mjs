import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const [command, ...args] = process.argv.slice(2);
if (command !== "build" && command !== "dev") {
  throw new Error("Expected a hosted Next.js build or dev command");
}

const next = fileURLToPath(new URL("./node_modules/next/dist/bin/next", import.meta.url));
const result = spawnSync(process.execPath, [next, command, ...args], {
  env: { ...process.env, SIM_HOSTED: "1" },
  stdio: "inherit",
});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
