## Summary
<!-- Concise description of what changed and why. -->

- **Branch:** `<type>/<scope>-<short-slug>`
- **Milestone / Ticket:** <!-- e.g., M004-R, M005-T01, DEF-13 -->
- **PR Title Format:** `<type>(<scope>): <imperative summary>`

## Skill Baseline Impact (`original_skill_snapshot/`)
- [ ] **No change** — baseline SHA-256 unchanged (`eb187f1d...3d9da`)
- [ ] **Extended via VentureOS adapters/wrappers** (baseline files untouched)
- [ ] **Baseline moved or amended** — documented in `CHANGELOG.md`, references updated, and SHA-256 manifest regenerated in this PR

## Verification Evidence
<!-- Paste real command output summaries only. Do not mark unexecuted checks PASS. -->
- [ ] Offline deterministic suite: `pytest tests -v --tb=short -W error::DeprecationWarning` (`__/__ passed`)
- [ ] Static governance scan passed (0 deprecated ADK template classes, 0 `PYTEST_CURRENT_TEST`)
- [ ] Local model eval (if applicable — record exact model, backend, pass/fail counts honestly): `N/A`
- [ ] **No cloud model calls** made and **no credentials** committed

## Version & Changelog
- [ ] `CHANGELOG.md` updated under `[Unreleased]`
- [ ] Version bump applied (if release PR): `pyproject.toml` + `ventureos/__init__.py` match
- [ ] Docs updated (if architecture, CLI, or runtime behavior changed)

## Checklist
- [ ] Scoped to one cohesive change
- [ ] Zero production synthetic fallbacks / test hooks added
- [ ] Ready for Squash merge (or `--no-ff` merge commit for milestone branch)
