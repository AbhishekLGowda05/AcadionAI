"use client";

import React from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { RECENT_ACTIVITIES, OVERVIEW_STATS, ATTENDANCE_CHART_DATA, QUICK_LINKS } from "@/lib/mock-data/dashboard";
import { Users, FileText, CalendarDays, Settings, TrendingUp } from "lucide-react";
import Link from 'next/link';
import { useAppSelector } from '@/store';

// Simple bar chart using native divs to avoid recharts hydration issues on initial build,
// normally we'd use the Shadcn <Chart> but for pure dummy data presentation standard blocks work great!
const IconMap: Record<string, React.ElementType> = {
  Users,
  FileText,
  CalendarDays,
  Settings
};

export default function DashboardPage() {
  const user = useAppSelector((state) => state.auth.user);
  const userLabel = [user?.first_name, user?.last_name].filter(Boolean).join(' ').trim() || user?.username || 'User';

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Dashboard Overview</h1>
        <p className="text-muted-foreground mt-2">
          Welcome back, {userLabel}! Here&apos;s what&apos;s happening today.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {OVERVIEW_STATS.map((stat, i) => (
          <Card key={i}>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">{stat.title}</CardTitle>
              {stat.trend === "up" && <TrendingUp className="h-4 w-4 text-emerald-500" />}
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{stat.value}</div>
              <p className="text-xs text-muted-foreground mt-1">
                {stat.description}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-7">
        <Card className="col-span-4">
          <CardHeader>
            <CardTitle>Attendance Overview</CardTitle>
            <CardDescription>
              Average daily attendance for the current week.
            </CardDescription>
          </CardHeader>
          <CardContent className="h-[300px] flex items-end justify-between px-6 pb-6 pt-10 gap-2">
            {ATTENDANCE_CHART_DATA.map((day, idx) => (
              <div key={idx} className="flex flex-col items-center flex-1 gap-2">
                <div 
                  className="w-full bg-primary/20 rounded-t-sm hover:bg-primary/40 transition-all relative group"
                  style={{ height: `${day.attendance}%` }}
                >
                  <span className="absolute -top-8 left-1/2 -translate-x-1/2 text-xs font-semibold opacity-0 group-hover:opacity-100 transition-opacity whitespace-nowrap bg-background border px-2 py-1 rounded shadow-sm">
                    {day.attendance}%
                  </span>
                </div>
                <span className="text-xs text-muted-foreground font-medium">{day.name}</span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card className="col-span-3">
          <CardHeader>
            <CardTitle>Recent Activities</CardTitle>
            <CardDescription>Latest updates across departments.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-6">
              {RECENT_ACTIVITIES.map((activity) => (
                <div key={activity.id} className="flex items-start gap-4">
                  <div className="flex h-9 w-9 items-center justify-center rounded-full border bg-muted/50">
                    <div className="h-2 w-2 rounded-full bg-primary" />
                  </div>
                  <div className="flex flex-col gap-1">
                    <p className="text-sm font-medium leading-none">{activity.title}</p>
                    <div className="flex items-center gap-2 text-xs text-muted-foreground">
                      <span>{activity.department}</span>
                      <span>•</span>
                      <span>{activity.time}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {QUICK_LINKS.map((link, i) => {
          const Icon = IconMap[link.icon] || FileText;
          return (
            <Link key={i} href={link.href}>
              <Card className="hover:bg-muted/50 transition-colors cursor-pointer border-dashed border-2">
                <CardHeader className="flex flex-row items-center gap-4 py-6">
                  <div className="h-10 w-10 bg-primary/10 rounded-lg flex items-center justify-center">
                    <Icon className="h-5 w-5 text-primary" />
                  </div>
                  <div>
                    <CardTitle className="text-sm font-medium">{link.title}</CardTitle>
                    <p className="text-xs text-muted-foreground mt-1">Go to module</p>
                  </div>
                </CardHeader>
              </Card>
            </Link>
          );
        })}
      </div>
    </div>
  );
}