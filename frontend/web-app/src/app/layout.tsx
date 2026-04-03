import type { Metadata } from "next";
import { Geist, Geist_Mono, Inter } from "next/font/google";
import "./globals.css";
import { cn } from "@/lib/utils";
import { AppProviders } from "@/components/providers";
import { SidebarWrapper } from "@/components/layout/sidebar-wrapper";
import { AuthBootstrap } from "@/components/auth/AuthBootstrap";
import { Toaster } from "@/components/ui/sonner";

const inter = Inter({ subsets: ['latin'], variable: '--font-sans' });

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "AcadionAI",
  description: "Next Generation School Operating System",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={cn("h-full", "antialiased", geistSans.variable, geistMono.variable, "font-sans", inter.variable)}
    >
      <body suppressHydrationWarning className="h-full min-h-full flex flex-col">
        <AppProviders>
          <AuthBootstrap />
          <div className="flex flex-1 flex-col h-full w-full">
            <SidebarWrapper>
              {children}
            </SidebarWrapper>
          </div>
          <Toaster />
        </AppProviders>
      </body>
    </html>
  );
}
