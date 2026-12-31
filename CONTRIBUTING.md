# Contributing & Engineering Standards

This document defines VentureOS's mandatory workflow for branches, Git worktrees, pull requests, semantic versioning, changelog hygiene, and changes to the versioned skill baseline (`original_skill_snapshot/`).

---

## 1. Branch Naming Format

Every change happens on a dedicated branch created from the active integration branch (`main`, or the current milestone branch prior to `main` promotion). **Direct commits to `main` are prohibited.**

Format: **`<type>/<scope>-<short-slug>`** (lowercase, hyphenated)

| Type | When to Use | Example |
| :--- | :--- | :--- |
| `feat` | New capability or milestone implementation | `feat/m005-phase4-drafting` |
| `fix` | Bug fix or regression repair | `fix/adk-workflow-ollama-model-env` |
| `refactor` | Structural reorganization without behavior change | `refactor/skill-baseline-layout` |
| `docs` | Documentation, ADRs, README, standards | `docs/governance-pr-workflow` |
| `test` | Test coverage, red-team tests, harnesses | `test/m004r-hitl-edge-cases` |
| `eval` | Local or authorized model evaluation tracks | `eval/ollama-native-json-adapter` |
| `chore` | Packaging, CI, release bumps, ignore rules | `chore/release-0.4.0` |

---

## 2. Git Worktrees (Parallel Development & Multi-Agent Work)

When working on multiple branches simultaneously (or running parallel engineering agents), isolate each branch in a Git worktree under `.worktrees/` (gitignored):

```powershell
# Create an isolated worktree on a new branch
git worktree add .worktrees/fix-ollama-env -b fix/adk-workflow-ollama-model-env

# List active worktrees
git worktree list

# Remove a worktree cleanly after its PR is merged
git worktree remove .worktrees/fix-ollama-env
git branch -d fix/adk-workflow-ollama-model-env
```

Never share one working tree across concurrent writers that edit overlapping files.

---

## 3. Commit, Pull Request & Merge Format

VentureOS uses **Conventional Commits** for commits, PR titles, and merge commits so `CHANGELOG.md` and release history stay machine-readable and auditable.

### Commit / PR Title Format
```text
<type>(<scope>): <imperative summary>
```
Examples:
- `feat(adk): wire VENTUREOS_OLLAMA_MODEL override into build_ventureos_app`
- `fix(blackboard): retry transient busy_timeout conflicts inside _write_tx`
- `refactor(contracts): relocate original_skill_snapshot to contracts/skill_baseline`
- `docs(governance): define PR, worktree, SemVer, and skill-baseline change policy`

### PR Rules
1. Fill out [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md) completely.
2. Keep PRs scoped to one cohesive change or milestone ticket.
3. Require passing CI (`.github/workflows/ci.yml`):
   - Versioned skill baseline SHA-256 check
   - Static AST governance scan (no deprecated ADK template classes, no `PYTEST_CURRENT_TEST`)
   - Offline deterministic `pytest` suite (`-W error::DeprecationWarning`)
4. **Merge strategy:**
   - **Squash and merge** for normal feature/fix/docs PRs (clean single commit matching the PR title).
   - **Merge commit (`--no-ff`)** only for milestone integration branches where preserving staged sub-commits aids audit traceability.
   - Delete merged branches promptly.
5. **Cloud model policy:** Never commit credentials, run cloud LLM calls in CI, or mark unexecuted checks as `PASS`.

---

## 4. Semantic Versioning (`MAJOR.MINOR.PATCH[-prerelease]`)

Versions follow [SemVer 2.0.0](https://semver.org/) and must stay synchronized across:
1. `pyproject.toml` (`[project].version`)
2. `ventureos/__init__.py` (`__version__`)
3. `CHANGELOG.md` (release heading + compare/commit note)
4. Annotated Git tag: `v<version>` (e.g., `git tag -a v0.4.0 -m "Release v0.4.0: M004-R ADK 2.0 recovery"`)

| Bump | Meaning |
| :--- | :--- |
| `MAJOR` | Breaking Blackboard schema, governance contract, or public workflow API changes |
| `MINOR` | Backwards-compatible milestones, features, adapters, or new specialist capabilities |
| `PATCH` | Backwards-compatible bug fixes, doc updates, packaging/CI fixes |
| `-rc.N` | Release candidate pending founder review/acceptance (e.g., `0.4.0rc1` / `v0.4.0-rc.1`) |

### Release Checklist
1. Branch `chore/release-<version>` from `main`.
2. Update `pyproject.toml`, `ventureos/__init__.py`, and promote `[Unreleased]` in `CHANGELOG.md`.
3. Open PR, verify CI green, merge.
4. Tag the merge commit (`git tag -a v<version> -m "..."`) and push tags (`git push origin v<version>`).

---

## 5. Skill Baseline Policy (`original_skill_snapshot/`)

`original_skill_snapshot/` is VentureOS's **versioned, auditable source-of-truth and reference baseline** — not an obstacle to progress, and not silently mutated.

- **Default rule (extend, don't overwrite):** Integrate and extend baseline capabilities through VentureOS modules (`ventureos/registry/`, `ventureos/qa/packet_checker.py`, `ventureos/experts/`, `ventureos/skills/`) so the original reference stays intact and easy to compare against.
- **When relocation or amendment is appropriate:** You **may** move, reorganize, or update baseline files in a dedicated PR (e.g., `refactor/skill-baseline-layout` or `chore/skill-baseline-v2.1`) **provided all 4 audit steps happen in the same PR**:
  1. Document **why** the baseline moved or changed in `CHANGELOG.md` (and an ADR if architectural).
  2. Update every loader, test, and CI reference atomically (no broken paths).
  3. Regenerate the SHA-256 baseline integrity manifest (currently `docs/m004r/evidence/snapshot_integrity_report.json`) with the new file list and aggregate digest.
  4. Record the change in the PR template's **Skill Baseline Impact** section.

CI automatically flags any undocumented hash mismatch so silent drift is impossible.

---

## 6. Local Verification Before Opening a PR

```powershell
# Full offline deterministic suite (zero network/cloud calls)
pytest tests -v --tb=short -W error::DeprecationWarning

# Optional speed flag on Windows if global pytest plugins are installed
pytest tests -v --tb=short -W error::DeprecationWarning -p no:logfire -p no:playwright -p no:Faker
```
