// Live protocol verification against an isolated synthetic project snapshot.
import assert from "node:assert/strict";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { fileURLToPath } from "node:url";
const demo = process.argv.includes("--public");
const { REPOMIND_TOKEN, REPO, SNAPSHOT } = process.env;
const client = new Client({ name: "repomind-check", version: "1" });
await client.connect(
  new StdioClientTransport({
    command: process.execPath,
    args: [fileURLToPath(new URL("server.mjs", import.meta.url))],
    env: { REPOMIND_PORT: "18006", REPOMIND_TOKEN },
  }),
);
try {
  const list = await client.listTools();
  assert.equal(list.tools.length, 5);
  const invoke = (name, args) =>
    client.callTool({
      name,
      arguments: { repository: REPO, snapshot: SNAPSHOT, ...args },
    });
  async function call(name, args) {
    const response = await invoke(name, args);
    assert(!response.isError, name + " rejected");
    const text = response.content[0].text;
    assert(!text.includes(REPOMIND_TOKEN));
    const data = JSON.parse(text);
    assert.equal(data.snapshot, SNAPSHOT);
    assert.equal(data.repository, REPO);
    console.log(name, "ok");
    return data.result;
  }
  const { refs } = await call("find_symbol", {
    query: demo ? "get_timestamp" : "tax",
  });
  const { file_id: file, node } = refs[0];
  assert(
    (await call("search_code", { query: demo ? "TimestampSigner" : "price" }))
      .refs.length,
  );
  assert(
    (
      await call("read_source_range", {
        file,
        start: refs[0].start_line,
        end: refs[0].start_line,
      })
    ).text.includes(demo ? "get_timestamp" : "def tax"),
  );
  const impact = await call("analyze_impact", { node });
  if (demo) {
    console.log("Potential consumers", impact.items.length);
    assert((await call("get_dependencies", { node })).edges.length);
  } else {
    assert.equal(impact.items.length, 4);
    const order = (await call("find_symbol", { query: "total" })).refs[0];
    assert(
      (await call("get_dependencies", { node: order.node })).edges.some(
        (e) => e.target === node,
      ),
    );
  }
  assert(
    (
      await invoke("find_symbol", {
        query: "tax",
        snapshot: crypto.randomUUID(),
      })
    ).isError,
  );
  assert(
    (await invoke("read_source_range", { file, start: 1, end: 41 })).isError,
  );
  console.log("Isolation and range denials ok");
} finally {
  await client.close();
}
