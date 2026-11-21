# Making the repository public

Checklist for switching `IgorLeshin/Vidmd` from private to public.

## Already done (in the repo)

- Removed `Vidmd.lnk` (it held the local machine name, user name, Windows SID
  and local paths) and added `*.lnk` to `.gitignore`. Note: the old commits
  still contain it; history is intentionally not rewritten.
- Relicensed from MIT to **GPL-3.0** (`LICENSE`, README badge + License
  section, About dialog). Required in practice: the released EXE bundles
  PyQt5 (GPL v3) and libmpv (GPL v2+).
- CI copies `LICENSE` into the release zip as `LICENSE.txt`.
- `GITHUB_URL` and README links use the exact `IgorLeshin/Vidmd` casing.
- New commits use the GitHub no-reply email
  (`git config --global user.email 187975037+IgorLeshin@users.noreply.github.com`). Old commits keep the original email; history is not rewritten.

## Before switching

- [ ] GitHub → Settings → Emails: enable **Keep my email addresses private**
      (and optionally **Block command line pushes that expose my email**).
- [ ] Review existing Releases. They become public too, including the
      `libmpv-bundled` release. Add a note to its description: libmpv is
      GPL-licensed, source at https://github.com/mpv-player/mpv.
- [ ] Old `v0.1.x` releases are labelled MIT and their zips have no license
      file. Either edit their notes or publish a new release built with GPL.
- [ ] Skim Issues / Actions logs, since they become public as well.

## Switching

- [ ] Settings → General → Danger Zone → **Change visibility** → Public.

## Right after switching

- [ ] Settings → Actions → General → *Fork pull request workflows*:
      **Require approval for first-time contributors** (or for all outside
      collaborators).
- [ ] Settings → Branches (or Rules → Rulesets): add **branch protection** for
      `main` (block force pushes and deletion; optionally require the `Tests`
      check to pass before merge).
- [ ] Security → **Private vulnerability reporting**: enable it, so issues can
      be reported privately instead of as public issues.
- [ ] Optional: add repository description, topics and website in the
      About panel on the repo page.
