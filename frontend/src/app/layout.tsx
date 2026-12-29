import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Territorio Conecta AI",
  description: "Inteligencia territorial aplicada a la educación superior",
};

// Aplica el tema guardado antes del primer pintado para evitar parpadeos
const themeScript = `try{var t=localStorage.getItem('tca_theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
