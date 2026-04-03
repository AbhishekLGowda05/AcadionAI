import React from "react";
import { Skeleton } from "@/components/ui/skeleton";

export default function HRLoading() {
  return (
    <div className="flex flex-col gap-6 w-full animate-pulse">
      {/* Header Skeleton */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="space-y-2">
          <Skeleton className="h-8 w-64 bg-primary/10" />
          <Skeleton className="h-4 w-96 max-w-full bg-primary/5" />
        </div>
        <Skeleton className="h-10 w-32 bg-primary/10" />
      </div>

      {/* Toolbar / Search Skeleton */}
      <div className="flex items-center justify-between py-4">
        <Skeleton className="h-9 w-[250px] bg-primary/5" />
        <Skeleton className="h-9 w-[100px] bg-primary/5" />
      </div>

      {/* Grid or List content skeleton */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
         <Skeleton className="h-40 w-full bg-primary/5" />
         <Skeleton className="h-40 w-full bg-primary/5" />
         <Skeleton className="h-40 w-full bg-primary/5" />
      </div>
      
      <div className="rounded-md border p-4 space-y-4 shadow-sm mt-4">
        <Skeleton className="h-10 w-full bg-primary/5" />
        <Skeleton className="h-16 w-full bg-primary/5" />
        <Skeleton className="h-16 w-full bg-primary/5" />
      </div>
    </div>
  );
}
