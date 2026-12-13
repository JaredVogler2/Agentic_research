# kiro-mcp-proxy

A stdio MCP server that wraps other MCP servers and bounds their results before they reach Kiro. It needs no custom agent loop, uses only the Python standard library (3.8+), and runs as one script.

## What it bounds

| Behavior | Config key |
|---|---|
| Clamp `per_page`, `limit`, `page_size`, `top` style integer args before forwarding. If the tool schema declares one and the call omits it, the cap is injected | `max_per_page`, `clamp_args` |
| Keep the first N rows of list-like JSON (a bare array, or an object with `rows`, `items`, `results`, `records`, `data`, `nodes`, `values`) and append total and omitted counts | `max_rows`, `row_keys` |
| Over `max_rows`, add per-column distinct counts and numeric min/max over all rows | automatic |
| Hard character cap with a marker | `max_chars`, `truncation_marker` |
| Save the full output to a 0600 file and put the path in the footer | `spill_dir` (default `<tmp>/kiro-mcp-proxy-<uid>`, refused if not private to the user) |
| Schema first: `describe_<upstream>` returns column names, types and row count, no rows | `describe_tools`, per tool `schema_only` |
| Trim tool and parameter descriptions; allow and deny lists per upstream (deny wins) | `max_description_chars`, `allow_tools`, `deny_tools` |
| Redact regex matches from output | `redact_patterns` |
| Per-tool overrides by glob on `<upstream>__<tool>` or the bare tool name | `tool_overrides` |
| Upstream crash, timeout or HTTP failure becomes an `isError` result | `request_timeout_s` |

Logs go to stderr. stdout carries only MCP JSON-RPC.

## Tool names

The proxy exposes `<upstream>__<tool>`. Kiro prefixes the MCP server name, so with the server named `bounded` in `mcp.json` the model sees `mcp_bounded_gitlab__get_issue` in hook events and `@bounded/gitlab__get_issue` as a tool selector.

## describe_<upstream>

`describe_<upstream>` runs a tool and returns only column names, types and row count. It refuses any tool that is not annotated `readOnlyHint: true` by the upstream (and not `destructiveHint`), unless the tool name matches a pattern in `policy.describe_allow_tools`. `readOnlyHint` is an upstream-supplied hint, so for upstreams you do not trust, set `describe_tools` to `false` or use `deny_tools`. Do not auto-approve `describe_*` for an upstream whose read-only annotations you have not checked.

## Output other than text

Redaction and row caps apply to `structuredContent` as well. If it changes, the bounded text replaces it. Non-text blocks (image, audio, resource) larger than `max_chars` are replaced by a short note.

## Windows

The proxy resolves upstream commands with `shutil.which`, so `npx` style `.cmd` shims start. stdin and stdout are forced to UTF-8 with LF line ends.

## Run it

Copy `proxy.example.json` somewhere, edit the upstreams, then:

```
python3 proxy/kiro_mcp_proxy.py --config /path/to/proxy.json
uvx --from "git+https://github.com/<owner>/<repo>#subdirectory=proxy" kiro-mcp-proxy --config /path/to/proxy.json
uvx --from ./proxy kiro-mcp-proxy --config /path/to/proxy.json
```

The config path can also come from `KIRO_MCP_PROXY_CONFIG`. `--stats-file <path>` appends one JSON line per call with `tool`, `raw_chars`, `returned_chars`, `truncated`. The `rough_tokens_est_chars_div_4` field is a rough estimate (characters divided by 4), not a tokenizer count and not billing.

**Migrating stats files.** Both `--stats-file` and `--events-file` require an existing private parent directory on POSIX. Stats in a typical 0755 project directory will stop recording. Use a fresh directory beneath a trusted path, for example `mkdir -m 700 .proxy-logs`, and pass `--stats-file .proxy-logs/stats.jsonl`. Keep logs local. The immediate parent and file must belong to the current user. The file must be regular, with one link. Neither may be a symlink. The writer uses mode 0600. Check stderr and confirm a new line after the first test call. Write failures leave serving enabled. Missing lines mean unavailable data. On other platforms, protect the directory with user-only ACLs.

An event's `coverage` describes one delivery. A complete event requires a successful, unchanged result with a terminal marker and a row count equal to the reported total. It cannot prove unique rows or a consistent snapshot across calls. If policy would modify a tool response carrying an advertised output schema, the proxy reports a tool error. Request a smaller authorized projection.

`${VAR}` in any config string is expanded from the environment when the proxy starts. A missing variable becomes an empty string and a warning is printed to stderr. Keep real secrets in the environment, never in the file.

## Kiro `mcp.json`

Python:

```json
{
  "mcpServers": {
    "bounded": {
      "command": "python3",
      "args": ["proxy/kiro_mcp_proxy.py", "--config", "proxy/proxy.json"],
      "env": {
        "GITLAB_TOKEN": "${GITLAB_TOKEN}",
        "TERADATA_DATABASE_URI": "${TERADATA_DATABASE_URI}",
        "MSSQL_CONNECTION_STRING": "${MSSQL_CONNECTION_STRING}"
      }
    }
  }
}
```

uvx:

```json
{
  "mcpServers": {
    "bounded": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/<owner>/<repo>#subdirectory=proxy",
               "kiro-mcp-proxy", "--config", "${HOME}/.kiro/proxy.json"],
      "env": { "GITLAB_TOKEN": "${GITLAB_TOKEN}" }
    }
  }
}
```

Kiro expands only env vars you approve in its `Mcp Approved Env Vars` setting. Expansion of `${HOME}` inside `args` is not documented by Kiro; use an absolute path if it does not expand. On Windows, `python3` may need to be `python` or `py`.

## Wrapping existing servers

See `proxy.example.json`.

- **gitlab**: a `url` upstream with `Authorization: Bearer ${GITLAB_TOKEN}`. The proxy sends static headers only. HTTP upstreams that require OAuth are not supported; use a personal access token.
- **teradata**: `command: uvx`, `args: ["teradata-mcp-server", "--profile", "dataScientist"]`, with `DATABASE_URI` from `${TERADATA_DATABASE_URI}`.
- **sqlserver**: `command: dab`, `args: ["start", "--mcp-stdio", "role:reader", "--config", "dab-config.json"]`.

When you route a server through the proxy, disable the direct entry in `mcp.json` so the model does not see both.

## Limits

- Only `tools/*`, `ping` and `initialize` are proxied. Resources and prompts are not.
- Upstream requests from server to client (sampling, roots) are refused.
- Bounding applies to text content and `structuredContent`. Images and other content types pass through unchanged.
- The proxy cannot see Kiro's token accounting. Measure with `--stats-file` and treat chars/4 as an estimate.

## Tests

```
python3 -m pytest -q tests/proxy
```
