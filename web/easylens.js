// Small touches for the Easy Lens nodes: their own colour, a live status line while Snap builds,
// and a button that opens the lens in Snap's Easy Lens web app.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const WITH_STATUS = new Set(["EasyLensBuild", "EasyLensSend", "EasyLensOpen", "EasyLensEffectDesign", "EasyLensEffectTrain", "EasyLensEffectLens"]);

function setStatus(node, text, cmd) {
  const w = node.widgets?.find((x) => x.name === "status");
  if (!w) return;
  w.value = cmd ? `${text}  ·  ${cmd}` : text;
  node.setDirtyCanvas?.(true, true);
}

function findNode(id) {
  const want = String(id).split(":").pop();
  const graphs = [app.graph, app.canvas?.graph].filter(Boolean);
  for (const g of graphs) {
    const n = g.getNodeById?.(Number(want)) ?? g.getNodeById?.(want);
    if (n) return n;
  }
  return null;
}

app.registerExtension({
  name: "EasyLens.SnapchatLens",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (!nodeData.name?.startsWith("EasyLens")) return;
    nodeType.title_text_color = "#a9fff7";
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = created?.apply(this, arguments);
      this.color = "#005969";
      this.bgcolor = "#112633";
      if (WITH_STATUS.has(nodeData.name)) {
        this.addWidget("text", "status", "ready when you are", () => {}, { serialize: false });
        if (nodeData.name !== "EasyLensSend") {
          this.addWidget("button", "Open in Easy Lens", null, () => {
            if (this.easylensUrl) window.open(this.easylensUrl, "_blank");
            else setStatus(this, "Build the lens first");
          }, { serialize: false });
        }
      }
      return r;
    };
    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
      executed?.apply(this, arguments);
      const info = message?.easylens?.[0];
      if (info) {
        setStatus(this, info.text);
        if (info.url) this.easylensUrl = info.url;
      }
    };
  },
  setup() {
    api.addEventListener("easylens.status", (e) => {
      const d = e.detail || {};
      const node = findNode(d.node);
      if (node) setStatus(node, d.text, d.cmd);
    });
  },
});
