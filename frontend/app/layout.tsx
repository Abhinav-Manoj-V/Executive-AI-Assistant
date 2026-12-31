import type { Metadata } from "next";
import type { ReactNode } from "react";

import { ThemePicker } from "@/components/theme-picker";
import "./globals.css";

export const metadata: Metadata = {
  title: "Executive AI Assistant",
  description: "Workspace dashboard for the Executive AI Assistant.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="antialiased">
      <body><ThemePicker />{children}</body>
    </html>
  );
}
