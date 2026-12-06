// frontend/pages/_app.tsx
import "@/styles/globals.css";
import type { AppProps } from 'next/app';
import localFont from 'next/font/local';
import { SessionProvider } from '../contexts/SessionContext';
import MainLayout from '../components/layouts/MainLayout';
import { useRouter } from 'next/router';
import { MotionProvider } from '../motion/react/Provider';
import ServiceModeBanner from '../components/layouts/ServiceModeBanner';
import { useEffect } from 'react';
import { installRipple } from '../lib/ripple';

// Self-hosted OFL fonts (styles/fonts/README.md), served from this app's own origin,
// so the browser never contacts a font CDN (B3 network allow-list).
const displayFont = localFont({
  src: [
    { path: '../styles/fonts/cormorantgaramond-500-latin.woff2', weight: '500', style: 'normal' },
    { path: '../styles/fonts/cormorantgaramond-600-latin.woff2', weight: '600', style: 'normal' },
  ],
  variable: '--font-display',
  display: 'swap',
  fallback: ['Georgia', 'Songti SC', 'SimSun', 'serif'],
});
const sansFont = localFont({
  src: [
    { path: '../styles/fonts/sourcesans3-400-latin.woff2', weight: '400', style: 'normal' },
    { path: '../styles/fonts/sourcesans3-500-latin.woff2', weight: '500', style: 'normal' },
    { path: '../styles/fonts/sourcesans3-600-latin.woff2', weight: '600', style: 'normal' },
  ],
  variable: '--font-sans',
  display: 'swap',
  fallback: ['system-ui', 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', 'sans-serif'],
});

const backendUrl = process.env.NEXT_PUBLIC_BACKEND_BASE_URL || 'http://127.0.0.1:8000';

export default function App({ Component, pageProps }: AppProps) {
  const router = useRouter();
  const isAuthPage = ['/login', '/register', '/forgot-password'].includes(router.pathname);
  // Ripple feedback on `.gw-ripple` controls: one delegated, purely visual listener (lib/ripple.ts).
  useEffect(() => installRipple(), []);

  return (
    <div className={`${displayFont.variable} ${sansFont.variable} font-sans`}>
      <SessionProvider>
        <MotionProvider>
          {/* E-5B B1: on every page, auth pages included. */}
          <ServiceModeBanner backendUrl={backendUrl} />
          <MainLayout isAuthPage={isAuthPage}>
            {/* Route entrance: a short opacity fade (CSS, keyed on the route; no movement,
                collapsed under reduced motion). Kept out of framer-motion so it adds no
                JavaScript to every page. */}
            <div key={router.pathname} className="flex w-full flex-grow flex-col motion-safe:animate-gw-fade">
              <Component {...pageProps} />
            </div>
          </MainLayout>
        </MotionProvider>
      </SessionProvider>
    </div>
  );
}
