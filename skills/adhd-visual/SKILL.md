---
name: adhd-visual
description: Visual pack for design tokens and assets. Use when building or editing UI, styling, CSS/SCSS/TSX/JSX/SVG, colors, type scales, spacing, radii, or image/SVG assets: lint hard-coded values against design-tokens.json and write/verify the .adhd asset manifest.
license: MIT
metadata:
  author: Moeraafatz
  version: "1.1.0"
---

# ADHD Visual Pack

Keep visual work on-system with pinned tokens and a deterministic asset manifest (stdlib only).

## Workflow
1. **Initialize tokens once:**
   ```bash
   python3 .adhd/bin/adhd.py visual init
   ```
   Creates `design-tokens.json` (`colors`, `type_scale`, `spacing`, `radii`), records a pinned constraint, and registers the `visual_tokens` verifier. Existing tokens are preserved unless `--force` is passed.
2. **Lint styling against tokens:**
   ```bash
   python3 .adhd/bin/adhd.py visual lint
   python3 .adhd/bin/adhd.py visual lint --json
   ```
   Scans CSS/SCSS/TSX/JSX/SVG for hard-coded colors (hex/rgb/hsl) and token-property sizes not in `design-tokens.json`. Exits `1` on violations. Use `visual-ignore` on a line only for a real exception.
3. **Track assets:**
   ```bash
   python3 .adhd/bin/adhd.py visual manifest
   ```
   Writes `.adhd/asset-manifest.json` with path, SHA-256, bytes, format, dimensions (PNG/JPEG/GIF/WebP/SVG/ICO), plus editable `purpose`, `source`, `license` fields that are preserved on regeneration. Registers the `visual_assets` verifier.
4. **Verify assets before done:**
   ```bash
   python3 .adhd/bin/adhd.py visual verify
   ```
   Exits `1` on missing, changed, or new unlisted assets.
5. **Enforce in the contract:**
   ```bash
   python3 .adhd/bin/adhd.py contract add --desc "Visuals use tokens and listed assets" --verify visual_tokens --verify visual_assets
   python3 .adhd/bin/adhd.py check
   ```
   Only `adhd check` flips `passes: true`. If `design-tokens.json` exists, `adhd init` auto-detects `visual_tokens`.
