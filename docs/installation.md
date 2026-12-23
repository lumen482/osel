---
title: "Install osel with pip: versions, pre-releases and upgrades"
description: "How to install osel from PyPI, pin a version, get the newest alpha and upgrade without breaking your baselines. Python 3.10 or newer."
---

# Installation and upgrading

## Requirements

Python 3.10–3.13 on Linux, macOS or Windows. The only runtime dependency is PyYAML. Reading lighteval Parquet
details files needs the optional `pyarrow` extra: `pip install "osel[lighteval]"` (0.1.0a7 or later).

## Install (alpha, from PyPI)

Use a virtual environment so osel doesn't affect other projects:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "osel==0.1.0a7"
osel --version
```

Pin the version. Alpha releases may change behavior between versions.

To try unreleased changes, install from source: `pip install "git+https://github.com/orridian/osel.git"`.

## Pre-releases and pinning

Every version on PyPI today is a pre-release (`0.1.0a7` is the newest). pip treats pre-releases as opt-in, so a few commands look as if osel is not published at all:

```console
$ pip index versions osel
ERROR: No matching distribution found for osel
```

Add `--pre` and the versions appear:

```console
$ pip index versions osel --pre
osel (0.1.0a7)
Available versions: 0.1.0a7, 0.1.0a6, 0.1.0a5, 0.1.0a4, 0.1.0a3, 0.1.0a2, 0.1.0a1
```

`pip install osel` works today only because no final release exists yet. Once one is published, `pip install osel` installs that final release and **skips newer alphas**, so pick the command that matches what you want:

| Command | Today (only pre-releases) | After a final release |
|---|---|---|
| `pip install osel` | installs the newest alpha | installs the newest final release, not a newer alpha |
| `pip install --pre osel` | installs the newest alpha | installs the newest version, alpha or final |
| `pip install "osel==0.1.0a7"` | installs exactly that version | installs exactly that version |

Use `--pre` when you want the newest alpha. Pin the exact version (`osel==0.1.0a7`) when you need a repeatable install, for example in CI or for a baseline you will compare later.

If `osel` isn't found after installing, the virtual environment probably isn't active. You can always use `python -m osel ...` instead.

## Upgrading

```bash
pip install --upgrade "osel==<new-version>"
```

Before upgrading:

1. Read the changelog for **Breaking changes** (pre-1.0 minor versions may contain them).
2. If a metric's `version` changed, old and new runs are no longer comparable. Regenerate your baseline with the new version in the same change.
3. Run `osel check` against your existing baseline once. If it exits `2`, read the message: it tells you what became incompatible.

## Uninstall

```bash
pip uninstall osel
```

Run records you created (`.osel/runs/`, `--output` files) are plain JSON. They stay where they are until you delete them.
