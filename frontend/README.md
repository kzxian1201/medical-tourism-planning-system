# GoWell MY — frontend

This is the planning workspace for GoWell MY. It is a Next.js app (pages router) written in React 19 and TypeScript, styled with Tailwind CSS. It uses Firebase Authentication and Firestore. Project overview: [`../README.md`](../README.md).

## Pages

| Route | Purpose |
|---|---|
| `/` | Home page: journey steps and scope boundaries |
| `/register`, `/login`, `/forgot-password` | Firebase email/password account |
| `/profile` | Planning profile: purpose, dates, budget, accessibility and dietary needs |
| `/plan` | The workspace: planning brief, AI concierge, journey timeline, option cards and the final itinerary |
| `/privacy-policy`, `/terms-of-service` | Draft legal pages, pending legal review |

The workspace talks to the backend through `POST /chat/stream` (Server-Sent Events), sending the user's Firebase ID token. `types/generated/contract.ts` is generated from the backend's JSON Schema (`npm run gen:types`). Don't edit it by hand.

## Setup

```bash
npm ci
npm run dev        # http://localhost:3000
```

Create `frontend/.env.local` (never commit it) with these settings:
- `NEXT_PUBLIC_BACKEND_BASE_URL`;
- the Firebase web-app settings `NEXT_PUBLIC_FIREBASE_API_KEY`, `_AUTH_DOMAIN`, `_PROJECT_ID`, `_STORAGE_BUCKET`, `_MESSAGING_SENDER_ID`, `_APP_ID` and `_MEASUREMENT_ID`.

## Checks

```bash
node --import ./test/support/register.mjs --test "test/*.test.mjs"   # unit tests
npx tsc --noEmit -p tsconfig.json --strict                           # strict type check (CI)
npm run lint
npm run build
```
