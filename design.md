# CharTiles site design

The public site reads like a nautical field guide. The inspection map and the CUGOS talk have their own styles.

## Layout

- Lead with the Shilshole Bay chart. Keep its soundings, contours and symbols unobstructed. Put the location and source below the image.
- On wide screens give the chart seven columns and the introduction five. On phones put the chart above the headline.
- Put the map action and the experimental data warning together. Preserve the warning verbatim.
- Organize tasks by what visitors can do, starting with inspection. Keep PMTiles details and the release manifest together.
- Center the guide and posts in a single reading column. Use ruled entries for the blog index and show draft status beside the date.

## Tokens

The Verdant theme in `src/components/verdant-theme.mjs` supplies colors, spacing, body type and code type. Use `src/styles/tokens.css` for site-specific roles.

- Paper uses `--colors-surface-100`. Reserve `--color-panel` for the developer instructions and code examples.
- Use `--color-heading` and `--font-display` for Georgia headings, with a local serif fallback.
- Use `--font-sans` for prose, navigation and captions. Reserve `--font-mono` for code.
- Use `--container` for the page width, `--gutter` for the outer margins and `--column-gap` between columns.
- Keep the article measure near 68 characters. Wrap long feature identifiers and code examples on small screens.

## Controls

Use a filled Verdant accent for the primary action and underlined text for secondary actions. Give both at least 48 pixels of height and navigation controls at least 44 pixels. Underline the current navigation link. Keep keyboard focus visible immediately.

## Motion and themes

Keep the page still. Use Verdant's system, light, dark and higher contrast colors. Preserve the original chart colors in every theme.
