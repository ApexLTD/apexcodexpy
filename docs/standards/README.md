# Standards

General engineering standards for projects built with `codex`. This folder is public: it must stay free of
company-, client-, host- or product-specific information.

- [STANDARDS.md](STANDARDS.md): stack, toolchain, layout, code and test conventions, git and release rules, dependencies.
- [AGENT-GUIDE.md](AGENT-GUIDE.md): working agreement for an agent (or person) working in one repository.
- [CLAUDE-BLOCK.md](CLAUDE-BLOCK.md): the short block `codex sync` maintains in each project's `CLAUDE.md`.

## What does not belong here

Project inventories, dependency pins per project, audit findings, vulnerability or secret-hygiene findings, client or
vendor names, hostnames and IPs, deploy and runner details, known production bugs. Keep those in a private location.
Before adding anything, ask: would I be comfortable if a stranger read this line?
