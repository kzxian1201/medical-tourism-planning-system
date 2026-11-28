# Self-hosted fonts

Latin subsets, downloaded once from Google Fonts (fonts.gstatic.com) and loaded with
`next/font/local` in `pages/_app.tsx`, so the browser never contacts a font CDN
(B3 network allow-list). Both families are licensed under the SIL Open Font License 1.1
(licence texts alongside). CJK text falls back to system fonts (PingFang SC, Microsoft YaHei).

| File | Family | Weight |
|---|---|---|
| cormorantgaramond-500-latin.woff2 | Cormorant Garamond | 500 |
| cormorantgaramond-600-latin.woff2 | Cormorant Garamond | 600 |
| sourcesans3-400-latin.woff2 | Source Sans 3 | 400 |
| sourcesans3-500-latin.woff2 | Source Sans 3 | 500 |
| sourcesans3-600-latin.woff2 | Source Sans 3 | 600 |
