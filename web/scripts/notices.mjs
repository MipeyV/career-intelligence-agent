// Preserve installed dependency licences with the separately built frontend.
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const lock = JSON.parse(
  fs.readFileSync(path.join(root, "package-lock.json"), "utf8"),
);
const sections = [
  "Career Workspace — third-party dependency notices\n\nIncludes installed build/test dependencies; not every listed package is in the browser bundle.",
];
for (const [relative, item] of Object.entries(lock.packages)) {
  if (!relative) continue;
  const directory = path.resolve(root, relative);
  if (
    !directory.startsWith(path.join(root, "node_modules") + path.sep) ||
    !fs.existsSync(directory)
  )
    continue;
  const manifest = JSON.parse(
    fs.readFileSync(path.join(directory, "package.json"), "utf8"),
  );
  let section = `${manifest.name}@${item.version}\nDeclared licence: ${item.license}\nSource: https://registry.npmjs.org/${manifest.name}/${item.version}\n`;
  const files = fs
    .readdirSync(directory)
    .filter(
      (name) =>
        /^(?:licen[cs]e|copying|notice)(?:[._-].*)?$/i.test(name) &&
        fs.statSync(path.join(directory, name)).isFile(),
    );
  for (const file of files)
    section += `\n${file}\n${fs.readFileSync(path.join(directory, file), "utf8")}\n`;
  if (!files.length)
    section +=
      "\nRefer to the package source distribution for its full licence and notices.\n";
  sections.push(section);
}
fs.writeFileSync(
  path.join(root, "dist/third-party-notices.txt"),
  sections.join("\n\n--------------------\n\n"),
);
