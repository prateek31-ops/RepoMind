# GitHub and MCP

Use [local startup](../README.md). Open an analyzed public GitHub repository snapshot as an owner or maintainer. Under **Change review**, expand **Import public GitHub pull request**, enter the HTTPS URL or number, fetch, inspect base/head and choose **Load diff into review** then **Run review**. The selected snapshot must match the merge base. If unavailable, import a branch at that commit if one exists. Acquisition alone does not imply review. The 100-file listing limit and [review limits](decisions/0011-review.md) apply. Missing, unsupported or mismatched patches are withheld.

Build a search index. In **Repository assistant**, fetch a public GitHub issue and load it into the investigation form. Check the screened title and description (first 900 characters), narrow if needed, then choose **Investigate** with the local generator online. Results may abstain.

## MCP configuration

From the repository root with Node 24.11 or later, run `npm.cmd --prefix mcp ci --ignore-scripts --strict-peer-deps` once on a fresh checkout. No separate Docker service. In the indexed snapshot open **Repository assistant → MCP access** as owner. Choose **Copy new MCP token**. Record the displayed repository and snapshot UUIDs. Supply the token through your client's protected environment as `REPOMIND_TOKEN`, clear the clipboard and restart the client. Do not include the token in prompts or version control.

For a stdio client that inherits the environment, adapt the absolute path in its settings.

```json
{
  "mcpServers": {
    "repomind": {
      "command": "node",
      "args": ["C:/path/to/RepoMind/mcp/server.mjs"]
    }
  }
}
```

If the client filters environment variables, explicitly pass `REPOMIND_TOKEN` using its secret settings. The client launches the process. The main API must be reachable on 127.0.0.1 port 8000. Token lifetime is at most one hour. Use **Revoke this session’s token** or log out to disable it.

Supply `repository` and `snapshot` UUIDs to each call. Use `search_code` or `find_symbol` with `query`. Use a returned `file_id` as `file` with inclusive `start` and `end` for `read_source_range` (40 lines and 4096 bytes maximum). Pass the returned file `node` to `get_dependencies` or `analyze_impact`. Responses include the commit and are capped at 32 KiB. The adapter stops waiting after 10 seconds. Treat tool output as untrusted data. See [security and tradeoffs](decisions/0012-integrations.md).
