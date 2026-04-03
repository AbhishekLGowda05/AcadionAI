"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { SidebarProvider } from "@/components/ui/sidebar";
import { AppSidebar } from "@/components/ui/app-sidebar";
import { Header } from "@/components/layout/header";

export function SidebarWrapper({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  
  // Exclude auth routes like /login, /forgot-password from the Dashboard wrapping
  const isAuthRoute = pathname?.startsWith('/login') || 
                      pathname?.startsWith('/forgot-password') || 
                      pathname?.startsWith('/reset-password') || 
                      pathname?.startsWith('/verify-otp');

  if (isAuthRoute) {
    return <>{children}</>;
  }

  return (
    <SidebarProvider>
      <AppSidebar />
      <main className="flex flex-1 flex-col w-full min-w-0">
        <Header />
        <div className="flex-1 space-y-4 p-4 sm:p-6 md:p-8 pt-6">
          {children}
        </div>
      </main>
    </SidebarProvider>
  );
}
