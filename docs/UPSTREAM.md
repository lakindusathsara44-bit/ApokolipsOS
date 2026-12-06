# Apokolips OS — upstream and licensing

Apokolips OS is a derivative distribution based on the public **Aurora OS** project by Luca Padovan:

- Upstream project: https://github.com/padovanl/auroraOS
- Upstream license: GNU General Public License v3.0 (GPL-3.0)
- This repository retains the upstream license and notices. Keep copyright and attribution notices in source files and redistributed documentation.

## What is being changed

This fork keeps the Debian base, desktop architecture, installer, build pipeline, and upstream components while developing its own identity:

- Apokolips OS name and distribution metadata
- black and cyan/electric-blue visual palette
- circular A emblem and boot animation
- GRUB and Plymouth boot presentation
- Calamares installer identity
- Apokolips-branded ISO and release assets

Internal package names, Python namespaces, service identifiers, and compatibility paths may continue to contain `aurora` until they can be migrated safely. Those identifiers are implementation details; changing them prematurely can break upgrades, installer modules, or desktop services.

## Development status

The initial branding foundation is in progress. A pull request is not a published ISO, and no build should be described as release-ready until the ISO build, static tests, boot tests, and VirtualBox installation tests have passed.
