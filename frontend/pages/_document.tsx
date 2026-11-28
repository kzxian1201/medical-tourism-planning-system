// frontend/pages/_document.tsx
// Sets the page language (WCAG 3.1.1). No scripts or external resources are added here.
import { Html, Head, Main, NextScript } from 'next/document';

export default function Document() {
  return (
    <Html lang="en">
      <Head />
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}
