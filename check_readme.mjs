import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(process.argv[2] ?? ".");
const readmes = ["README.md", "README.zh-CN.md"];
const errors = [];

for (const name of readmes) {
  const path = resolve(root, name);
  if (!existsSync(path)) {
    errors.push(`${name}: missing README`);
    continue;
  }
  const text = readFileSync(path, "utf8");
  const links = text.matchAll(/\[[^\]]*\]\(([^)]+)\)/g);
  for (const match of links) {
    const target = match[1].split("#")[0].trim();
    if (!target || /^[a-z][a-z0-9+.-]*:/i.test(target) || target.startsWith("/")) continue;
    if (!existsSync(resolve(root, target))) {
      errors.push(`${name}: missing local link ${target}`);
    }
  }
  const commands = text.matchAll(/\buv\s+run\s+(examples\/[^\s`]+\.py)\b/g);
  for (const match of commands) {
    if (!existsSync(resolve(root, match[1]))) {
      errors.push(`${name}: missing command target ${match[1]}`);
    }
  }
}

if (errors.length > 0) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log("README links and example commands are valid.");
