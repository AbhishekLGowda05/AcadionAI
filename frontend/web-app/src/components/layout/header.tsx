"use client";

import React from 'react';
import { SidebarTrigger } from "@/components/ui/sidebar";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { LogOut, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useAppDispatch, useAppSelector } from "@/store";
import { logoutThunk } from "@/store/auth/authSlice";
import { toast } from "sonner";

export function Header() {
  const dispatch = useAppDispatch();
  const router = useRouter();
  const user = useAppSelector((state) => state.auth.user);
  const status = useAppSelector((state) => state.auth.status);

  const handleLogout = async () => {
    try {
      await dispatch(logoutThunk()).unwrap();
      toast.success("Logged out");
    } finally {
      router.push("/login");
    }
  };

  const handleProfile = () => {
    router.push("/profile");
  };

  if (status === "loading" && !user) {
    return (
      <header className="sticky top-0 z-40 flex h-14 bg-primary text-primary-foreground shadow w-full items-center gap-4 px-4 sm:h-16 sm:px-6 md:px-8">
        <div className="flex items-center gap-2">
          <SidebarTrigger className="-ml-1 text-primary-foreground hover:bg-primary-foreground/20 hover:text-primary-foreground" />
        </div>
      </header>
    );
  }

  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(" ").trim();
  const initials = fullName
    ? fullName.split(" ").map((s) => s[0]).join("").slice(0, 2).toUpperCase()
    : user?.username?.slice(0, 2).toUpperCase() ?? "GU";

  return (
    <header className="sticky top-0 z-40 flex h-14 bg-primary text-primary-foreground shadow w-full items-center gap-4 px-4 sm:h-16 sm:px-6 md:px-8 py-4!">
      <div className="flex items-center gap-2">
        <SidebarTrigger className="-ml-1 text-primary-foreground hover:bg-primary-foreground/20 hover:text-primary-foreground" />
        <div className="flex items-center gap-2 ml-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary-foreground text-primary">
            <span className="font-bold text-sm tracking-wider">{initials}</span>
          </div>
          <span className="font-semibold hidden sm:inline-block">
            {user?.school_id ? user.school_id : "Acadion Demo"}
          </span>
        </div>
      </div>

      <div className="flex flex-1 items-center justify-end gap-2">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button type="button" className="rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring">
              <Avatar className="h-8 w-8 cursor-pointer hover:opacity-80 transition-opacity">
                <AvatarImage src={user?.profile_picture_url ?? "https://github.com/shadcn.png"} alt="@user" />
                <AvatarFallback className="bg-primary/10 text-primary font-medium tracking-wider">{initials}</AvatarFallback>
              </Avatar>
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel className="font-normal">
              <div className="flex flex-col space-y-1">
                <p className="text-sm font-medium leading-none">{fullName || user?.username || "Guest User"}</p>
                <p className="text-xs leading-none text-muted-foreground uppercase tracking-wider">
                  {user?.role || "UNKNOWN ROLE"}
                </p>
              </div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem className="cursor-pointer" onClick={handleProfile}>
              <User className="mr-2 h-4 w-4" />
              <span>Profile</span>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem className="cursor-pointer text-destructive focus:text-destructive" onClick={handleLogout}>
              <LogOut className="mr-2 h-4 w-4" />
              <span>Logout</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
