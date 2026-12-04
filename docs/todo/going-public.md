# Making the repository public

Checklist for switching `IgorLeshin/Vidmd` from private to public. The repo
is meant as a read-only portfolio project: it will be archived right after
it goes public.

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

## Before switching

- [ ] Optional: add a note to the `libmpv-bundled` release description:
      libmpv is GPL-licensed, source at https://github.com/mpv-player/mpv.
- [ ] Optional: delete the local backup of the pre-rewrite history
      (`E:\Source\Vidmd-backup-before-rewrite.bundle`) — it still contains
      the old email and `Vidmd.lnk`.
- [ ] Optional: ask GitHub Support to purge cached pre-rewrite commits
      (reachable only by their exact old hash).

## Switching

- [ ] Settings → General → Danger Zone → **Change visibility** → Public.
- [ ] Settings → General → Danger Zone → **Archive this repository**. Makes
      the repo fully read-only (no issues, PRs, comments or pushes — for the
      owner too). Unarchive to resume work.

## If the repo is ever unarchived for further work

- [ ] Settings → Actions → General → *Fork pull request workflows*:
      **Require approval for all outside collaborators**.
- [ ] Settings → Rules → Rulesets: protect `main` (block force pushes and
      deletion; optionally require the `Tests` check to pass).
- [ ] Security → **Private vulnerability reporting**: enable it.
- [ ] Disable Issues / Projects, and limit pull requests, if it should stay
      portfolio-only.
