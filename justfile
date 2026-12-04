# List the recipes
default:
    @just --list

# Regenerate everything: SVGs, PNGs, tokens, web fonts, the web guide and branding.pdf
build: png fonts site pdf

# SVGs and tokens/colors.css
svg:
    uv run tools/build_logo.py --svg-only

# SVGs, tokens/colors.css and every PNG and ICO (needs rsvg-convert and ImageMagick)
png:
    uv run tools/build_logo.py

# fonts/web/: the web fonts and fonts.css
fonts:
    uv run tools/build_fonts.py

# docs/index.html, the web guide
site:
    uv run tools/build_site.py

# branding.pdf (needs Chromium)
pdf:
    uv run tools/build_pdf.py

# Check every SVG against the brand rules
check:
    uv run tools/check_assets.py

# Check the npm package: what it ships, and that every export and font resolves
package:
    npm test

# What CI runs: regenerate the checked files, fail on any difference, check the rules and the package
ci: svg fonts site
    git diff --exit-code
    uv run tools/check_assets.py
    npm test
