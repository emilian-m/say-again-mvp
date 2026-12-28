import { readFileSync } from "node:fs";

// Vite inventories modules actually included in the output chunks.
export const license = { fileName: "bundled-licenses.json" };
const fileName = "third-party-licenses.txt";
const read = (file) => readFileSync(file, "utf8").trim();

export const notices = {
  name: "say-again-notices",
  apply: "build",
  generateBundle: {
    order: "post",
    handler(_, bundle) {
      const entries = JSON.parse(bundle[license.fileName].source);
      if (!entries.length) this.error("Missing frontend dependency inventory");
      const sections = entries.map(({ name, version, text }) => {
        if (!text) this.error(`Missing license text for ${name}@${version}`);
        // Vite reads the main LICENSE only. Keep the additional notices too.
        if (name === "es-toolkit")
          text += "\n\n" + read("node_modules/es-toolkit/NOTICE");
        if (name === "lucide-react")
          text += "\n\n" + read("src/feather-license.txt");
        return `${name}@${version}\n\n${text}`;
      });
      // Vite's generated browser helpers use virtual module IDs.
      sections.push(
        read("node_modules/vite/LICENSE.md")
          .split("\n# Licenses of bundled dependencies")[0]
          .trim(),
      );
      delete bundle[license.fileName];
      this.emitFile({
        type: "asset",
        fileName,
        source:
          sections.join("\n\n----------------------------------------\n\n") +
          "\n",
      });
    },
  },
  transformIndexHtml() {
    return [
      {
        tag: "a",
        attrs: {
          href: "./" + fileName,
          rel: "license",
          style: "justify-content:center",
        },
        children: "Third-party licenses",
        injectTo: "body",
      },
    ];
  },
};
