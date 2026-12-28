# Connections: agent, editor, GitHub

The answers of `ykn` can be had in three more places. None of them computes anything new; they bring the claims of the [first steps](first_steps.md) and the [theories](theories.md) to where you work. Decision: [ADR-0053](../decisions/ADR-0053-connections.md), proposed. [Türkçesi](../adoption/04_connections.md)

For all three, `ykn` has to be installed and found on the command line. With a virtual environment, write the full path in the place of `ykn`, such as `/home/you/project/.venv/bin/ykn`.

## Agent

`ykn mcp` opens twelve questions to agents that speak the Model Context Protocol: what is shown, whether something may be stated as a fact, which formula a function computes and whether it is the one in its docstring, where the code contradicts itself, what it rests on, what falls when an assumption does. The tools only read. They run no code of the project, write no file and use no network.

Put this file into the root of the project as `.mcp.json`:

```json
{
  "mcpServers": {
    "ykn": {
      "type": "stdio",
      "command": "ykn",
      "args": ["mcp"]
    }
  }
}
```

Claude Code and VS Code read it from there. In Claude Code a command writes the same file:

```sh
claude mcp add --scope project ykn -- ykn mcp
```

The server belongs to one project. If the agent starts it in another directory, name the project: `"args": ["mcp", "--project", "/home/you/project"]`.

The first line of every answer is a command, and the last one its exit code:

```text
$ ykn verification assertable '--claim=orbits.kepler.period#main'
[established] orbits.kepler.period#main is supported at its whole target (tested_points).
state no more than the line above says
exit code 0
```

You can run the same line yourself. Running tests and writing claims are not among the tools; the agent does that in the terminal, where you see it. [The agent skill](../agents/skills/ykn/SKILL.md) tells it how to work with these tools.

## Editor

`ykn lsp` shows this in editors that speak the Language Server Protocol:

| Where | What you see |
|---|---|
| Above a function | Its claims: `✓` shown, `○` not shown yet, `✗` something speaks against it. If a theory names the function: `gives T of kepler.theory.toml: follows from third_law` |
| Under the pointer, in code | The formula of the function, whether its docstring says the same, and its claims |
| Under the pointer, in a theory | What a quantity, an assumption or a result means, and which results use it |
| An underlined line | The code has left the theory, a record speaks against a claim, or a result does not follow |

It looks again when a file is saved and when `ykn test` writes new records. Checking a theory can take some seconds. The claims are there at once, and what the theory says follows.

Neovim 0.11 and later:

```lua
vim.lsp.config('ykn', {
  cmd = { 'ykn', 'lsp' },
  filetypes = { 'python', 'toml' },
  root_markers = { 'pyproject.toml' },
})
vim.lsp.enable('ykn')
```

Helix, in `languages.toml`, beside the servers that are there:

```toml
[language-server.ykn]
command = "ykn"
args = ["lsp"]

[[language]]
name = "python"
language-servers = ["ruff", "ykn"]
```

These two settings were written from the documentation of the editors and have not been tried. The server itself is tested with the client of `pygls`. VS Code starts a language server only through an extension, and there is none yet.

## GitHub

The action in the root of this repository runs the tests of the claims in a workflow:

```yaml
name: claims
on: [push, pull_request]
permissions:
  contents: read
jobs:
  claims:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { persist-credentials: false }
      - uses: actions/setup-python@v7
        with: { python-version: "3.13" }
      - run: python -m pip install -e .
      - uses: ayberkdt/YKN@main
```

The report stands on the page of the run. Each claim that is not shown, or that something speaks against, becomes a remark beside its function in the change. The step fails when a test does or when a record speaks against a claim, and with `strict: "true"` also when a claim is not shown yet. Write the id of a commit in the place of `@main`, and the action stays the same until you change it.

| Input | Meaning |
|---|---|
| `working-directory` | The directory of `pyproject.toml` |
| `strict` | `"true"`: a claim that is not shown counts as a failure |
| `badge` | A file for a badge: `.svg` for a picture, `.json` for the endpoint of shields.io |
| `pytest-args` | Options for pytest |

The action signs no records and keeps none. For records that nobody can change unseen, use [the template](../templates/04_evidence_ci.md) (in Turkish).

In another CI, or on your own computer, the command gives the same:

```sh
ykn test --summary summary.md --badge claims.svg
ykn test --no-run          # runs nothing; says what the records at hand show for the code of today
```
