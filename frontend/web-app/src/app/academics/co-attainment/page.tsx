import React from "react";
import { getCOAttainment } from "@/lib/mock-data/academics";
import { COAttainmentChart } from "./co-attainment-chart";
import { Button } from "@/components/ui/button";
import { Download } from "lucide-react";

export default async function COAttainmentPage() {
  const data = await getCOAttainment();

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">CO Attainment</h1>
          <p className="text-muted-foreground mt-2">
            Visualize macro-level Course Outcome attainments spanning multiple disciplines.
          </p>
        </div>
        <Button size="sm" variant="outline" className="h-9">
          <Download className="mr-2 h-4 w-4" />
          Export Report
        </Button>
      </div>

      <div className="mt-4">
        {/* Lazy loaded Client Chart component hydrated with mapped props from the Server! */}
        <COAttainmentChart data={data} />
      </div>
    </div>
  );
}