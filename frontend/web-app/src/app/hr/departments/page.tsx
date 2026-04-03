import React from "react";
import { getDepartments } from "@/lib/mock-data/hr";
import { Button } from "@/components/ui/button";
import { Plus, Building2, Users } from "lucide-react";
import { Card, CardHeader, CardContent, CardTitle, CardDescription } from "@/components/ui/card";

export default async function DepartmentsPage() {
  const depts = await getDepartments();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Organization Departments</h1>
          <p className="text-muted-foreground mt-2">
            Structural groupings, budget IDs, and designated department heads.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Add Department
        </Button>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        {depts.map((d, i) => {
          const edgeColors = ["bg-blue-500", "bg-emerald-500", "bg-purple-500", "bg-amber-500", "bg-rose-500"];
          return (
            <Card key={d.id} className="relative shadow-sm hover:shadow-md transition-all border-border overflow-hidden">
               <div className={`absolute top-0 left-0 right-0 h-1 ${edgeColors[i % edgeColors.length]}`} />
               <CardHeader className="pt-6">
                 <div className="flex justify-between items-start">
                   <CardTitle className="text-xl flex items-center gap-2">
                     <Building2 className="h-5 w-5 text-muted-foreground" />
                     {d.name}
                   </CardTitle>
                 </div>
                 <CardDescription className="font-medium pt-2">
                   Head: <span className="text-foreground">{d.headName}</span>
                 </CardDescription>
               </CardHeader>
               <CardContent>
                  <div className="flex items-center justify-between bg-muted/30 p-3 rounded-lg">
                     <span className="text-sm font-medium flex items-center gap-2 text-muted-foreground">
                        <Users className="h-4 w-4" /> Capacity
                     </span>
                     <span className="font-bold text-lg">{d.employeeCount}</span>
                  </div>
                  <div className="text-xs text-muted-foreground text-right mt-3 font-mono">
                     Budget Code: {d.budgetCode}
                  </div>
               </CardContent>
            </Card>
          )
        })}
      </div>
    </div>
  );
}