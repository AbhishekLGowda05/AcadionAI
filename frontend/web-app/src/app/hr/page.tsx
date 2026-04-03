import React from "react";
import { getStaff, getDepartments } from "@/lib/mock-data/hr";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Users, Building2, TrendingUp, UserMinus } from "lucide-react";
import { Button } from "@/components/ui/button";

export default async function HRDashboard() {
  const staff = await getStaff();
  const depts = await getDepartments();

  const totalStaff = staff.length;
  const activeStaff = staff.filter(s => s.status === "Active").length;
  const leaves = staff.filter(s => s.status === "On Leave").length;

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">HR Dashboard</h1>
          <p className="text-muted-foreground mt-2">
            Overview of personnel metrics, active departments, and payroll statuses.
          </p>
        </div>
        <Button size="sm">Export Report</Button>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
        <Card className="shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Headcount</CardTitle>
            <Users className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-primary">{totalStaff}</div>
            <p className="text-xs text-muted-foreground mt-1 flex items-center gap-1">
              Active: {activeStaff}
            </p>
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Departments</CardTitle>
            <Building2 className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{depts.length}</div>
            <p className="text-xs text-muted-foreground mt-1">Cross-functional teams</p>
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Staff on Leave</CardTitle>
            <UserMinus className="h-4 w-4 text-amber-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-amber-500">{leaves}</div>
            <p className="text-xs text-muted-foreground mt-1 text-amber-500/80">Pending approvals: 0</p>
          </CardContent>
        </Card>
        
        <Card className="shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Retention</CardTitle>
            <TrendingUp className="h-4 w-4 text-emerald-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-emerald-500">98%</div>
            <p className="text-xs text-muted-foreground mt-1">Rolling 12 months</p>
          </CardContent>
        </Card>
      </div>
      
      <div className="grid gap-6 md:grid-cols-2">
         {/* Department Spread */}
         <Card className="shadow-sm">
           <CardHeader>
             <CardTitle>Department Headcounts</CardTitle>
           </CardHeader>
           <CardContent>
             <div className="space-y-4">
                {depts.slice(0,4).map((d) => (
                  <div key={d.id} className="flex items-center justify-between text-sm">
                     <span className="font-medium">{d.name}</span>
                     <span className="font-bold tabular-nums text-muted-foreground">{d.employeeCount}</span>
                  </div>
                ))}
             </div>
           </CardContent>
         </Card>
      </div>
    </div>
  );
}
