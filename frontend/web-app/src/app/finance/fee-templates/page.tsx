import React from "react";
import { getFeeTemplates } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Plus, LayoutTemplate } from "lucide-react";
import { Card, CardHeader, CardContent, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default async function FeeTemplatesPage() {
  const templates = await getFeeTemplates();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Fee Templates</h1>
          <p className="text-muted-foreground mt-2">
            Packaged pricing configurations composed of multiple base components.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Build Template
        </Button>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        {templates.map((tpl, i) => {
          const colors = ["bg-blue-500", "bg-purple-500", "bg-emerald-500"];
          const borderC = colors[i % colors.length];

          return (
            <Card key={tpl.id} className="relative shadow-sm border-border hover:shadow-md transition-all overflow-hidden">
               <div className={`absolute top-0 left-0 right-0 h-1 ${borderC}`} />
               <CardHeader className="pt-5 pb-2">
                 <div className="flex justify-between items-start">
                   <div>
                     <CardTitle className="text-lg flex items-center gap-2">
                       <LayoutTemplate className="h-4 w-4 text-muted-foreground" />
                       {tpl.name}
                     </CardTitle>
                     <CardDescription className="mt-1 flex items-center gap-2">
                       <span className="font-mono text-xs">{tpl.id}</span>
                       <Badge variant="secondary" className="font-normal">{tpl.frequency}</Badge>
                     </CardDescription>
                   </div>
                 </div>
               </CardHeader>
               <CardContent className="pt-4">
                  <div className="bg-muted/30 rounded-lg p-3">
                     <p className="text-xs text-muted-foreground mb-2">Composed Elements:</p>
                     <div className="flex flex-wrap gap-1">
                        {tpl.includedComponents.map(c => (
                          <Badge key={c} variant="outline" className="text-xs bg-card">{c}</Badge>
                        ))}
                     </div>
                  </div>
                  
                  <div className="mt-4 flex items-end justify-between border-t border-border pt-3">
                     <span className="text-sm font-medium text-muted-foreground">Cumulative Value</span>
                     <span className="text-xl font-bold text-primary font-mono">${tpl.totalAmount.toLocaleString()}</span>
                  </div>
               </CardContent>
            </Card>
          )
        })}
      </div>
    </div>
  );
}