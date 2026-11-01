// frontend/pages/_app.tsx
import "@/styles/globals.css";
import type { AppProps } from 'next/app';
import { SessionProvider } from '../contexts/SessionContext';
import MainLayout from '../components/layouts/MainLayout';
import { useRouter } from 'next/router';
import { MotionProvider } from '../motion/react/Provider';

export default function App({ Component, pageProps }: AppProps) {
  const router = useRouter();
  const isAuthPage = ['/login', '/register', '/forgot-password'].includes(router.pathname);

  return (
    <SessionProvider>
      <MotionProvider>
        <MainLayout isAuthPage={isAuthPage}>
          <Component {...pageProps} />
        </MainLayout>
      </MotionProvider>
    </SessionProvider>
  );
}