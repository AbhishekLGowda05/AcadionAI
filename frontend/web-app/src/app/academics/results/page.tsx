import React from "react";
import { getGrades } from "@/lib/mock-data/academics";
import { Button } from "@/components/ui/button";
import { Download, CheckCircle, BarChartHorizontal } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default async function ResultsPage() {
  const rs = await getGrades(); // Re-using Grades proxy data to denote Results Publication
  const totalProcessed = rs.length;

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Results Declaration</h1>
          <p className="text-muted-foreground mt-2">
            Compute cumulative GPAs, declare final statuses, and generate scorecards.
          </p>
        </div>
        <Button size="sm" className="h-9">
          <CheckCircle className="mr-2 h-4 w-4" />
          Declare Final Results
        </Button>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <Card className="border-border shadow-sm">
           <CardHeader>
             <CardTitle className="flex items-center gap-2">
               <BarChartHorizontal className="h-5 w-5 text-primary" />
               Term Overview
             </CardTitle>
             <CardDescription>Processed Results Count</CardDescription>
           </CardHeader>
           <CardContent>
             <div className="flex justify-between items-center bg-muted/40 p-4 rounded-lg">
                <div className="space-y-1">
                  <span className="text-sm font-medium text-muted-foreground">Fall 2026</span>
                  <div className="text-3xl font-bold">{totalProcessed} <span className="text-base text-muted-foreground font-normal">Records evaluated</span></div>
                </div>
                <Badge className="bg-emerald-500 text-white">100% Processed</Badge>
             </div>
           </CardContent>
        </Card>

        <Card className="border-border shadow-sm">
           <CardHeader>
             <CardTitle>Recent Action</CardTitle>
             <CardDescription>Scorecard generation</CardDescription>
           </CardHeader>
           <CardContent>
             <div className="flex flex-col gap-3">
               {rs.slice(0, 3).map((r, i) => (
                 <div key={r.id} className="flex justify-between items-center text-sm border-b pb-2 last:border-0 last:pb-0">
                    <span className="font-medium text-primary">{r.studentId} - {r.subject}</span>
                    <Button variant="ghost" size="sm" className="h-7 text-xs px-2"><Download className="h-3 w-3 mr-1"/> PDF</Button>
                 </div>
               ))}
             </div>
           </CardContent>
        </Card>
      </div>
    </div>
  );
}