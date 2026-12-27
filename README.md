# Skills

Personal Agent Skills collection for Cursor, Claude Code, Codex, and other Agent Skills–compatible hosts.

![skills.sh](https://skills.sh/b/thedevdavid/skills)

Layout follows the Agent Skills monorepo convention (`skills/<name>/SKILL.md`), as used by collections like [anthropics/skills](https://github.com/anthropics/skills).

This repo is the **personal engineering skill monorepo**. Product packs (capture, PARA, handoff, onboarding) live in a separate repo: [thedevdavid/second-skills](https://github.com/thedevdavid/second-skills).

## Catalog

| Skill | Description |
|-------|-------------|
| [prune-tests](skills/prune-tests/) | Audit existing test suites case by case and delete or consolidate low-value checks |
| [upgrade-dependencies](skills/upgrade-dependencies/) | Research dependency/skill bumps, ledger required migrations, implement required only |
| [write-skill](skills/write-skill/) | Guide creation of a new Agent Skill from a real workflow or session |
| [review-skill](skills/review-skill/) | Audit an Agent Skill for triggers, structure, portability, and judgment quality |
| [verify-before-done](skills/verify-before-done/) | Gate completion on labeled acceptance evidence; stop unnecessary polling |
| [review-diff](skills/review-diff/) | Two-axis diff review: standards compliance vs intent match |
| [mcp-evals](skills/mcp-evals/) | Verify MCP servers and Apps with protocol/authority conformance and real-model vendor evals |
| [de-sandbag](skills/de-sandbag/) | Audit and remediate agent sandbagging, rigged tests, spec weakening, bloat, and slow gates (manual-only) |

## Install

### Skills CLI

```sh
npx skills add thedevdavid/skills
# or a single skill:
npx skills add thedevdavid/skills --skill prune-tests
```

### Manual

| Host | Typical path |
|------|----------------|
| Shared (Codex / Cursor / Grok) | `~/.agents/skills/<skill-name>/` |
| Cursor (project) | `.cursor/skills/<skill-name>/` |
| Claude Code | `~/.claude/skills/<skill-name>/` |

```sh
mkdir -p ~/.agents/skills
git clone --depth 1 https://github.com/thedevdavid/skills.git /tmp/thedevdavid-skills
cp -R /tmp/thedevdavid-skills/skills/prune-tests ~/.agents/skills/prune-tests
```

## Repository layout

```
skills/
├── prune-tests/
│   ├── SKILL.md
│   ├── README.md
│   ├── agents/
│   └── references/
├── upgrade-dependencies/
│   ├── SKILL.md
│   ├── README.md
│   ├── agents/
│   └── references/
├── write-skill/
│   ├── SKILL.md
│   ├── README.md
│   ├── agents/
│   └── references/
├── review-skill/
│   ├── SKILL.md
│   ├── README.md
│   ├── agents/
│   └── references/
├── verify-before-done/
│   ├── SKILL.md
│   ├── README.md
│   ├── agents/
│   └── references/
├── review-diff/
│   ├── SKILL.md
│   ├── README.md
│   ├── agents/
│   └── references/
├── mcp-evals/
│   ├── SKILL.md
│   ├── README.md
│   ├── agents/
│   └── references/
└── de-sandbag/
    ├── SKILL.md
    ├── README.md
    ├── agents/
    ├── references/
    └── scripts/
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).
