import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Talent Promo",
  description: "A resume concierge for tailoring one role at a time",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
