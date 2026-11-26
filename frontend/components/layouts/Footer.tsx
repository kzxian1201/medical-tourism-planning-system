// frontend/components/layouts/Footer.tsx
import React from 'react';
import Link from 'next/link';

const Footer: React.FC = () => {
  return (
    <footer className="w-full py-8 bg-black/20 backdrop-blur-md border-t border-white/5 text-gray-500 text-sm text-center">
      <div className="container mx-auto">
        <p className="mb-3">© {new Date().getFullYear()} GoWell MY. All rights reserved.</p>
        <div className="flex justify-center space-x-6">
          <Link href="/privacy-policy" className="hover:text-primary-light transition-colors">Privacy Policy</Link>
          <Link href="/terms-of-service" className="hover:text-primary-light transition-colors">Terms of Service</Link>
        </div>
      </div>
    </footer>
  );
};

export default Footer;