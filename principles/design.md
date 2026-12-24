# Design principles

The Squadra look, from the wordmark (the set square is the 'a'). Source of truth for colours and type:
`docs/assets/css/site.css`; brand sheet: `docs/brand.html`.

## Tokens
- Paper `#FBF7EC` (page), navy `#182231` (ink, dark panels), vermilion `#FE6E3B` (accent, markers, set-square
  bullets). Muted text `#5b6472` or darker (never lighter than `#767676` on paper). Lines `#E3DCC8`.
- Type: Inter (body), Inter Tight (display). Card corner `18px 18px 18px 3px`; ruler ticks under headings.
- Status pills: Live = navy filled, In progress = vermilion outline, Planned = grey outline.

## Charts and pitches
- No plotly on the platform pages (plain SVG); plotly only inside the standalone reports.
- Pitches vertical, attacking upwards; keeper panels show the own half with the own goal at the bottom.
  18 zones = 6 bands x 3 lanes. Heat maps in blues (`BLUE()` in `docs/mop/maps.js`).
- League comparisons in greys with the club in colour (club colour from its kit, readability-capped).
- Good = `#2f9e6a`, bad = `#d9534f`, only where direction is clear; categorical palettes avoid red/green pairs alone.
- Logos on scatters, the focus club larger on a ring; podiums with headshots for player rankings.

## Pages
- Every page works over plain http (GitHub Pages) with no build step; data is JSON under `docs/mop/data`.
- Bump the `?v=` cache tag on the HTML files whenever CSS or JS changes.
- Text never overflows a card: names wrap at spaces only; long lists scroll inside their box.
- Footer carries the copyright note for match data and pictures.
