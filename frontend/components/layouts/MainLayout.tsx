// frontend/components/layouts/MainLayout.tsx
// App shell on the still "rain-washed" canvas. The random wallpaper and the global
// pointer light were removed (UX-24; wallpapers have no licence record, OD-P2-04).
import React from 'react';
import Header from './Header';
import Footer from './Footer';

interface MainLayoutProps {
  children: React.ReactNode;
  isAuthPage: boolean;
}

const MainLayout: React.FC<MainLayoutProps> = ({ children, isAuthPage }) => (
  <div className="flex min-h-screen flex-col bg-gw-canvas text-gw-ink">
    <a
      href="#main"
      className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[90] focus:rounded-control focus:bg-white focus:px-4 focus:py-3 focus:font-semibold focus:text-gw-ink focus:shadow-veil"
    >
      Skip to main content
    </a>
    {!isAuthPage && <Header />}
    <main id="main" tabIndex={-1} className="relative flex w-full flex-grow flex-col focus:outline-none">
      {children}
    </main>
    {!isAuthPage && <Footer />}
  </div>
);

export default MainLayout;
