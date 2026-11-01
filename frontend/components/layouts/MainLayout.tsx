// frontend/components/layouts/MainLayout.tsx
import React, { useState, useEffect, useRef } from 'react';
import Header from './header';
import Footer from './footer';

const wallpapers = [
  { path: '/wallpapers/wallpaper1.jpg', lightColor: 'rgba(106, 139, 255, 0.25)' },
  { path: '/wallpapers/wallpaper2.jpg', lightColor: 'rgba(106, 139, 255, 0.25)' },
  { path: '/wallpapers/wallpaper3.jpg', lightColor: 'rgba(106, 139, 255, 0.25)' },
  { path: '/wallpapers/wallpaper4.jpg', lightColor: 'rgba(106, 139, 255, 0.25)' },
  { path: '/wallpapers/wallpaper5.jpg', lightColor: 'rgba(106, 139, 255, 0.25)' },
  { path: '/wallpapers/wallpaper6.jpg', lightColor: 'rgba(106, 139, 255, 0.25)' },
];

interface MainLayoutProps {
  children: React.ReactNode;
  isAuthPage: boolean;
}

const MainLayout: React.FC<MainLayoutProps> = ({ children, isAuthPage }) => {
  const layoutRef = useRef<HTMLDivElement>(null);
  const [currentWallpaper, setCurrentWallpaper] = useState<string>('');
  const [currentLightColor, setCurrentLightColor] = useState<string>('');

  useEffect(() => {
    const randomWallpaper = wallpapers[Math.floor(Math.random() * wallpapers.length)];
    setCurrentWallpaper(randomWallpaper.path);
    setCurrentLightColor(randomWallpaper.lightColor);

    const handleMouseMove = (e: MouseEvent) => {
      if (layoutRef.current) {
        layoutRef.current.style.setProperty('--mouse-x', `${e.clientX}px`);
        layoutRef.current.style.setProperty('--mouse-y', `${e.clientY}px`);
      }
    };

    globalThis.addEventListener('mousemove', handleMouseMove);
    return () => globalThis.removeEventListener('mousemove', handleMouseMove);
  }, []);

  return (
    <div
      ref={layoutRef}
      className="min-h-screen flex flex-col font-inter text-gray-100 selection:bg-primary-light selection:text-primary-dark"
      style={{
        backgroundImage: `
          radial-gradient(circle at var(--mouse-x, 50%) var(--mouse-y, 50%), ${currentLightColor} 0%, transparent 35%),
          radial-gradient(at 15% 25%, rgba(106, 139, 255, 0.2) 0%, transparent 60%),
          radial-gradient(at 85% 75%, rgba(156, 122, 255, 0.2) 0%, transparent 60%),
          linear-gradient(to bottom, rgba(26, 32, 44, 0.6), rgba(45, 55, 72, 0.6)),
          url(${currentWallpaper})
        `,
        backgroundSize: 'cover',
        backgroundPosition: 'center',
        backgroundAttachment: 'fixed',
      }}
    >
      {!isAuthPage && <Header />}
      <main className="flex-grow flex flex-col w-full relative z-10">
        {children}
      </main>
      {!isAuthPage && <Footer />}
    </div>
  );
};

export default MainLayout;