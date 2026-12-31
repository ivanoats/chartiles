const files = import.meta.glob('../assets/blue-star*.webp', {eager: true, import: 'default'});

/** Return src and srcset for the widths that scripts/hero/build.py writes. */
export function getImageSet(name) {
  const at = width => files[`../assets/${name}-${width}.webp`].src;
  return {
    src: at(1600),
    srcset: [960, 1600, 2400].map(width => `${at(width)} ${width}w`).join(', '),
  };
}
