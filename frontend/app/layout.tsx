import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "JarvisOS",
  description: "Personal multi-agent AI assistant",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
