// frontend/pages/_app.tsx
import "@/styles/globals.css";
import type { AppProps } from 'next/app';
import { SessionProvider } from '../contexts/SessionContext';
import MainLayout from '../components/layouts/MainLayout';
import { useRouter } from 'next/router';
import { MotionProvider } from '../motion/react/Provider';
import ServiceModeBanner from '../components/layouts/ServiceModeBanner';

const backendUrl = process.env.NEXT_PUBLIC_BACKEND_BASE_URL || 'http://127.0.0.1:8000';

export default function App({ Component, pageProps }: AppProps) {
  const router = useRouter();
  const isAuthPage = ['/login', '/register', '/forgot-password'].includes(router.pathname);

  return (
    <SessionProvider>
      <MotionProvider>
        {/* E-5B B1: on every page, auth pages included. */}
        <ServiceModeBanner backendUrl={backendUrl} />
        <MainLayout isAuthPage={isAuthPage}>
          <Component {...pageProps} />
        </MainLayout>
      </MotionProvider>
    </SessionProvider>
  );
}