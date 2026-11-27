// Rebuilds SonTinhMZ Map024 "BaviTown" through the two MCP servers:
// the companion (paint_tiles, capture_stamp, place_stamp, render_map_image) and
// Redseb rpgmaker-mz (delete_map_event, create_transfer).
// Usage (from anywhere): node tools/build_bavitown.mjs <path to SonTinhMZ> <preview.png>
// Needs the companion server built at COMP below and network or npx cache for rpgmaker-mz-mcp@1.4.0.
// Close the RPG Maker MZ editor first. This replaces Map024 completely (it supersedes gen_bavitown.py).
import fs from "node:fs";

const [PROJ, OUT] = process.argv.slice(2);
const MAP = 24, W = 48, H = 39, HOUSE_MAP = 25;
const COMP = "/Volumes/SSD_1TB/Projects/rpgmaker-mz-companion-mcp";
const SDK = COMP + "/node_modules/@modelcontextprotocol/sdk/dist/esm/client/";
const { Client } = await import(SDK + "index.js");
const { StdioClientTransport } = await import(SDK + "stdio.js");

async function connect(command, args, env) {
  const c = new Client({ name: "bavi-builder", version: "1" });
  await c.connect(new StdioClientTransport({ command, args, env: { ...process.env, ...env }, stderr: "ignore" }));
  return c;
}
const comp = await connect("node", [COMP + "/dist/index.js", "--project", PROJ]);
const rs = await connect("npx", ["-y", "rpgmaker-mz-mcp@1.4.0"], { RPGMAKER_PROJECT_PATH: PROJ });

async function call(client, name, args) {
  const r = await client.callTool({ name, arguments: args }, undefined, { timeout: 300000 });
  const text = (r.content || []).filter((x) => x.type === "text").map((x) => x.text).join("\n");
  if (r.isError) throw new Error(`${name} failed: ${text.slice(0, 400)}`);
  return { r, text };
}
const paint = (operations) => call(comp, "paint_tiles", { mapId: MAP, operations });
const cellsOf = (pred) => {
  const out = [];
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (pred(x, y)) out.push({ x, y });
  return out;
};
const chunks = (a, n = 400) => Array.from({ length: Math.ceil(a.length / n) }, (_, i) => a.slice(i * n, i * n + n));

// ---- layout -------------------------------------------------------------
const RIVER = { y0: 29, y1: 31 };            // water rows
const ROAD_X = [23, 24, 25];                  // north-south main road, bridge and gate opening
const STAMPS = [                              // [name, srcMap, sx, sy, w, h, dx, dy]
  ["bavi_house", 12, 6, 11, 7, 8, 6, 3],      // resident house (door leads to Map025)
  ["bavi_cabin", 13, 13, 8, 8, 7, 14, 4],
  ["bavi_sheds", 13, 20, 4, 17, 6, 24, 5],    // from the roofs down, no cut trees
  ["bavi_plaza", 13, 16, 17, 15, 13, 17, 13],
  ["bavi_inn", 12, 6, 21, 10, 9, 5, 16],      // without the tree row and the crop field
  ["bavi_market", 13, 32, 23, 7, 8, 34, 14],
  ["bavi_well", 13, 9, 25, 4, 6, 39, 21],
  ["bavi_gate", 13, 16, 34, 14, 5, 17, 34],
];
const inStamp = (x, y) => STAMPS.some(([, , , , w, h, dx, dy]) => x >= dx && x < dx + w && y >= dy && y < dy + h);
const isRiver = (x, y) => y >= RIVER.y0 && y <= RIVER.y1;
// Ragged forest edge: 3-5 tiles deep at the sides, 2-4 at the top, from a fixed hash so every
// run gives the same map.
const hash = (a, b) => { const v = Math.sin(a * 12.9898 + b * 78.233) * 43758.5453; return v - Math.floor(v); };
const depth = (side, i, min, spread) => min + Math.floor((hash(side, Math.floor(i / 2)) + hash(side, Math.floor(i / 2) + 1)) / 2 * (spread + 1));
const isForest = (x, y) => !isRiver(x, y) && (
  x < depth(1, y, 3, 2) || x > W - 1 - depth(2, y, 3, 2) || y < depth(3, x, 3, 2) || y > H - 1 - depth(4, x, 4, 1));

// ---- 1. clear the map: grass on layer 0, nothing above -------------------
await paint([
  { type: "rect", tile: { sheet: "A2", kind: 16 }, layer: 0, x: 0, y: 0, width: W, height: H },
  ...[1, 2, 3, 4, 5].map((layer) => ({ type: "rect", tile: 0, layer, x: 0, y: 0, width: W, height: H })),
]);

// ---- 2. forest floor and trees ------------------------------------------
// (the forest floor is painted after the trees are chosen, under the forest and every tree)
// Trees are 2 wide x 3 tall (B 104/105 crown top, 112/113 crown, 120/121 trunk). Rows of trees
// every 2 tiles, odd rows shifted one column. Trunks go on layer 2 and crowns on layer 3, so a
// lower tree's crown always draws over the trunk of the tree above it.
const crown = [], trunk = [];
for (let band = 0, ty = -1; ty < H; band++, ty += 2) {
  for (let tx = (band % 2) - 1; tx < W; tx += 2) {
    const cells = [[0, 0, 104], [1, 0, 105], [0, 1, 112], [1, 1, 113], [0, 2, 120], [1, 2, 121]];
    if (hash(tx * 7 + 3, ty * 5 + 1) < 0.12) continue;   // leave some gaps
    const fp = [[0, 0], [1, 0], [0, 1], [1, 1], [0, 2], [1, 2]].map(([ox, oy]) => [tx + ox, ty + oy]);
    const ok = ([x, y]) => x < 0 || x >= W || y < 0 || y >= H || isForest(x, y);
    if (!ok(fp[4]) || !ok(fp[5]) || fp.filter(ok).length < 4) continue;
    if (fp.some(([x, y]) => isRiver(x, y) || inStamp(x, y))) continue;
    for (const [ox, oy, id] of cells) {
      const x = tx + ox, y = ty + oy;
      if (x < 0 || x >= W || y < 0 || y >= H) continue;
      (oy === 2 ? trunk : crown).push({ x, y, id });
    }
  }
}
const treeCell = new Set([...crown, ...trunk].map(({ x, y }) => `${x},${y}`));
for (const c of chunks(cellsOf((x, y) => isForest(x, y) || treeCell.has(`${x},${y}`))))
  await paint([{ type: "cells", tile: { sheet: "A2", kind: 32 }, layer: 0, cells: c }]);
for (const [layer, list] of [[2, trunk], [3, crown]]) {
  const byId = new Map();
  for (const { x, y, id } of list) (byId.get(id) ?? byId.set(id, []).get(id)).push({ x, y });
  for (const [id, cells] of byId) for (const c of chunks(cells)) await paint([{ type: "cells", tile: id, layer, cells: c }]);
}

// ---- 3. river ------------------------------------------------------------
await paint([{ type: "rect", tile: { sheet: "A1", kind: 6 }, layer: 0, x: 0, y: RIVER.y0, width: W, height: RIVER.y1 - RIVER.y0 + 1 }]);

// ---- 4. buildings and set pieces from Map012 / Map013 ---------------------
for (const [name, src, sx, sy, w, h, dx, dy] of STAMPS) {
  await call(comp, "capture_stamp", { mapId: src, x: sx, y: sy, width: w, height: h, name, includeEvents: false, overwrite: true });
  await call(comp, "place_stamp", { mapId: MAP, x: dx, y: dy, name, includeEvents: false });
}
// The house and inn blocks carry half trees cut off at the source map's edge; erase pine tiles there.
const PINE = new Set([104, 105, 112, 113, 120, 121]);
const data = JSON.parse(fs.readFileSync(`${PROJ}/data/Map${String(MAP).padStart(3, "0")}.json`, "utf8")).data;
const cut = [];
for (const [name, , , , w, h, dx, dy] of STAMPS.filter(([n]) => n === "bavi_house" || n === "bavi_inn"))
  for (let y = dy; y < dy + h; y++) for (let x = dx; x < dx + w; x++) for (const layer of [2, 3])
    if (PINE.has(data[layer * W * H + y * W + x])) cut.push({ layer, x, y });
for (const layer of [2, 3]) {
  const cells = cut.filter((c) => c.layer === layer).map(({ x, y }) => ({ x, y }));
  if (cells.length) await paint([{ type: "cells", tile: 0, layer, cells }]);
}
console.log("erased cut pine tiles:", cut.length);

// ---- 5. dirt roads (A2 kind 29 on layer 1) -------------------------------
const road = [];
const addRect = (x, y, w, h) => { for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) road.push({ x: i, y: j }); };
addRect(8, 11, 33, 2);          // street along the north row of houses
addRect(23, 11, 3, 2);          // into the plaza's north bridge
addRect(6, 26, 37, 2);          // street south of the plaza
addRect(10, 25, 2, 1);          // inn door down to the street
addRect(36, 22, 2, 4);          // market down to the street
addRect(23, 26, 3, 8);          // plaza south bridge, river bridge, gate
await paint([{ type: "cells", tile: { sheet: "A2", kind: 29 }, layer: 1, cells: road.filter((c) => !inStamp(c.x, c.y) || c.y >= 26 || c.y <= 12) }]);

// ---- 6. bridge over the river (B 19 rail, 20 planks, 21 rail) ------------
const rows = []; for (let y = RIVER.y0; y <= RIVER.y1; y++) rows.push(y);
await paint([
  { type: "cells", tile: 19, layer: 3, cells: rows.map((y) => ({ x: ROAD_X[0], y })) },
  { type: "cells", tile: 20, layer: 3, cells: rows.map((y) => ({ x: ROAD_X[1], y })) },
  { type: "cells", tile: 21, layer: 3, cells: rows.map((y) => ({ x: ROAD_X[2], y })) },
]);

// ---- 7. doors between BaviTown and the resident house --------------------
const listEvents = async (mapId) => JSON.parse((await call(rs, "get_map_events", { mapId })).text);
for (const ev of await listEvents(MAP).then((r) => r.events ?? r).catch(() => [])) {
  if (ev && /Cửa nhà dân/.test(ev.name)) await call(rs, "delete_map_event", { mapId: MAP, eventId: ev.id });
}
const DOOR = JSON.parse(process.env.DOOR ?? '{"x":10,"y":9}');   // the resident house door in BaviTown
if (DOOR) {
  await call(rs, "create_transfer", { mapId: MAP, x: DOOR.x, y: DOOR.y, targetMapId: HOUSE_MAP, targetX: 6, targetY: 8, idiom: "player_touch", name: "Cửa nhà dân", direction: "up" });
  for (const ev of await listEvents(HOUSE_MAP).then((r) => r.events ?? r)) {
    if (ev && /Ra BaviTown/.test(ev.name)) await call(rs, "delete_map_event", { mapId: HOUSE_MAP, eventId: ev.id });
  }
  await call(rs, "create_transfer", { mapId: HOUSE_MAP, x: 6, y: 11, targetMapId: MAP, targetX: DOOR.x, targetY: DOOR.y + 1, idiom: "player_touch", name: "Ra BaviTown", direction: "down" });
}

// ---- 8. render -------------------------------------------------------------
const { r } = await call(comp, "render_map_image", { mapId: MAP, tileSize: 24, showEvents: "both" });
const img = (r.content || []).find((x) => x.type === "image");
if (img) fs.writeFileSync(OUT, Buffer.from(img.data, "base64"));
console.log("rendered", OUT);
await comp.close();
await rs.close();
