# CharTiles site design

The public site reads like a nautical field guide. The inspection map and the CUGOS talk have their own styles.

## Layout

- Lead with the photo of Blue Star at anchor in Langley. Set the CharTiles name in the sky behind the mast and trees. `scripts/hero/build.py` makes the photo sizes and the matching cutout.
- Keep the Shilshole Bay chart in the hero. Keep its soundings, contours and symbols unobstructed. Put the location and source below the image.
- On wide screens put the introduction and chart on the open water, clear of the boats. On smaller screens put them below the photo, with the introduction first.
- Put the map action and the experimental data warning together. Preserve the warning verbatim.
- Organize tasks by what visitors can do, starting with inspection. Keep PMTiles details and the release manifest together.
- Center the guide and posts in a single reading column. Use ruled entries for the blog index and show draft status beside the date.

## Tokens

The Verdant theme in `src/components/verdant-theme.mjs` supplies colors, spacing, body type and code type. Use `src/styles/tokens.css` for site-specific roles.

- Paper uses `--colors-surface-100`. Reserve `--color-panel` for the developer instructions and code examples.
- Use `--color-heading` and `--font-display` for Georgia headings, with a local serif fallback.
- The large homepage name is an outline of Encode Sans Expanded in small capitals, made by `scripts/hero/name.py`. It contrasts with the serif headings. Don't use that style elsewhere.
- Use `--font-sans` for prose, navigation and captions. Reserve `--font-mono` for code.
- Use `--container` for the page width, `--gutter` for the outer margins and `--column-gap` between columns.
- Keep the article measure near 68 characters. Wrap long feature identifiers and code examples on small screens.

## Controls

In the hero, the primary action uses the orange of Blue Star's kayak. Use that orange nowhere else. Use a filled Verdant accent for the primary action and underlined text for secondary actions. Give both at least 48 pixels of height and navigation controls at least 44 pixels. Underline the current navigation link. Keep keyboard focus visible immediately.

## Motion and themes

Keep the page still. Use Verdant's system, light, dark and higher contrast colors. Preserve the original chart and photo colors in every theme.
