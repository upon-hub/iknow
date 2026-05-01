import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "EduTutor",
  description: "Curriculum-aware learning OS — Phase A",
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
