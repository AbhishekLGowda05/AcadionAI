import React from "react";
import { getCOAttainment } from "@/lib/mock-data/academics";
import { COAttainmentChart } from "../co-attainment/co-attainment-chart"; // re-utilizing our client chart!
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Activity, TrendingUp, TrendingDown, Layers } from "lucide-react";

export default async function AnalyticsPage() {
  const data = await getCOAttainment();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Academic Analytics</h1>
          <p className="text-muted-foreground mt-2">
            Comprehensive metric tracking for institutional performance over time.
          </p>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
        <Card className="shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Average Attendance</CardTitle>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-primary">89.4%</div>
            <p className="text-xs text-muted-foreground mt-1 flex items-center gap-1">
              <TrendingUp className="h-3 w-3 text-emerald-500" /> <span className="text-emerald-500">+2.1%</span> from last week
            </p>
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Overall GPA</CardTitle>
            <Layers className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-primary">3.4/4.0</div>
            <p className="text-xs text-muted-foreground mt-1 flex items-center gap-1">
              <TrendingUp className="h-3 w-3 text-emerald-500" /> <span className="text-emerald-500">+0.2</span> this semester
            </p>
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Failing Students</CardTitle>
            <TrendingDown className="h-4 w-4 text-destructive" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-destructive">14</div>
            <p className="text-xs text-muted-foreground mt-1 flex items-center gap-1">
              <TrendingDown className="h-3 w-3 text-emerald-500" /> <span className="text-emerald-500">-5</span> from last term
            </p>
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Top Performing Class</CardTitle>
            <TrendingUp className="h-4 w-4 text-emerald-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">12-Sci</div>
            <p className="text-xs text-muted-foreground mt-1">
              Average score: 91%
            </p>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
         {/* Re-use the existing client chart wrapped by our new server component wrapper design natively! */}
         <COAttainmentChart data={data} />
         
         <Card className="shadow-sm">
            <CardHeader className="bg-muted/10 pb-8">
              <CardTitle className="text-xl">Subject Mastery Map</CardTitle>
              <CardDescription>Visualizing grading curves</CardDescription>
            </CardHeader>
            <CardContent className="h-[300px] flex items-center justify-center text-muted-foreground text-sm border-t border-border">
               [ Radar Chart Rendering via specialized hook ] <br/>
               (Using mock decoupling logic currently)
            </CardContent>
         </Card>
      </div>
    </div>
  );
}