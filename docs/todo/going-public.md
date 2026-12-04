# Making the repository public

Checklist for switching `IgorLeshin/Vidmd` from private to public. The repo
is a read-only portfolio project for everyone but the owner.

## Already done

- Removed `Vidmd.lnk` (it held the local machine name, user name, Windows SID
  and local paths) and added `*.lnk` to `.gitignore`.
- **History rewritten** with `git filter-repo` (2026-12-04): `Vidmd.lnk` is
  purged from every commit, and every commit / tag now uses the GitHub
  no-reply email `187975037+IgorLeshin@users.noreply.github.com` instead of
  the personal one. `main` and all tags were force-pushed; all commit hashes
  changed, so any other clone must be re-cloned, not pulled.
- New commits use the no-reply email
  (`git config --global user.email 187975037+IgorLeshin@users.noreply.github.com`).
- GitHub → Settings → Emails: **Keep my email addresses private** is on.
- Full history scanned for secrets (API keys, tokens, private keys): none.
  No Actions secrets or deploy keys on the repo; the default workflow token
  is read-only.
- Relicensed from MIT to **GPL-3.0** (`LICENSE`, README badge + License
  section, About dialog). Required in practice: the released EXE bundles
  PyQt5 (GPL v3) and libmpv (GPL v2+).
- CI copies `LICENSE` into the release zip as `LICENSE.txt`.
- Releases `v0.1.0`–`v0.1.3` (MIT-era, zips without a license file) were
  deleted. Their git tags are kept — the `v0.2.0` notes link to
  `v0.1.3...v0.2.0`. Remaining releases: `v0.2.0` (has `LICENSE.txt`) and
  `libmpv-bundled` (used by CI).
- `GITHUB_URL` and README links use the exact `IgorLeshin/Vidmd` casing.
- Repository topics added in the About panel.

## Switched to public (2026-12-04) — not archived

The repo is public but **not archived**, so the owner can keep pushing. It is
locked down to be as read-only as possible for everyone else (solo project,
all changes come from the owner):

- **Issues** and **Projects** disabled (Wiki and Discussions were already off).
- **Pull requests**: creation limited to collaborators
  (`pull_request_creation_policy: collaborators_only`) — outsiders cannot
  open PRs; the owner still can.
- **Ruleset "Protect main"** (default branch): blocks deletion and
  non-fast-forward (force) pushes. Normal pushes work. To force-push again
  (e.g. another history rewrite), temporarily disable it in
  Settings → Rules → Rulesets.
- **Ruleset "Protect release tags"** (`refs/tags/v*`): blocks deletion,
  force-update and update — a published release tag can never move; a bad
  release is fixed by releasing the next version. Creating new tags is
  allowed, so `release.bat` works. The `libmpv-bundled` tag is deliberately
  not covered (that release is deleted and recreated to update the DLL).
- **Actions** → fork pull request workflows: approval required for **all
  external contributors**.
- **Secret scanning** + **push protection** enabled.
- **Dependabot alerts** enabled (alerts only; security-update PRs off).

What cannot be locked on a public personal repo: **forks** (always allowed;
they don't affect this repo and GPL-3.0 permits them) and **commit comments**
(only Moderation → Interaction limits, max 6 months at a time, or archiving
closes them). Stars / watchers are harmless.

## Remaining (optional)

- [ ] Add a note to the `libmpv-bundled` release description: libmpv is
      GPL-licensed, source at https://github.com/mpv-player/mpv.
- [ ] Delete the local backup of the pre-rewrite history
      (`E:\Source\Vidmd-backup-before-rewrite.bundle`) — it still contains
      the old email and `Vidmd.lnk`.
- [ ] Ask GitHub Support to purge cached pre-rewrite commits (reachable only
      by their exact old hash).
- [ ] Security → **Private vulnerability reporting** — left off (issues are
      disabled, so there is no public channel to replace).
- [ ] To freeze the project completely: Settings → Danger Zone →
      **Archive this repository** (read-only for the owner too; reversible).
