import React from "react";
import { getStaff } from "@/lib/mock-data/hr";
import { Button } from "@/components/ui/button";
import { Plus, Search, MoreHorizontal } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export default async function StaffManagementPage() {
  const staff = await getStaff();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Staff Records</h1>
          <p className="text-muted-foreground mt-2">
            Centralized directory for all teaching, admin, and active support personnel.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" />
          Add Employee
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search Employee ID or Name..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[80px]">ID</TableHead>
              <TableHead className="w-[250px]">Employee Details</TableHead>
              <TableHead>Department</TableHead>
              <TableHead>Joined</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {staff.map((employee, i) => {
               const isActive = employee.status === "Active";
               const isLeave = employee.status === "On Leave";
               const colorClasses = ["text-blue-600 bg-blue-100", "text-emerald-600 bg-emerald-100", "text-purple-600 bg-purple-100"];
               
               return (
                <TableRow key={employee.id} className="hover:bg-muted/30 transition-colors">
                  <TableCell className="font-semibold text-muted-foreground">{employee.id}</TableCell>
                  <TableCell>
                     <div className="flex items-center gap-3">
                         <Avatar className="h-9 w-9">
                           <AvatarFallback className={`text-xs font-bold ${colorClasses[i % colorClasses.length]}`}>
                             {employee.name.substring(0, 2).replace('.', '')}
                           </AvatarFallback>
                         </Avatar>
                         <div className="flex flex-col">
                            <span className="font-medium text-foreground">{employee.name}</span>
                            <span className="text-xs text-muted-foreground">{employee.role}</span>
                         </div>
                     </div>
                  </TableCell>
                  <TableCell>{employee.department}</TableCell>
                  <TableCell className="text-muted-foreground tabular-nums tracking-tight">{employee.joinDate}</TableCell>
                  <TableCell>
                    <Badge variant={isActive ? "default" : isLeave ? "outline" : "destructive"}>
                      {employee.status}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right">
                     <Button variant="ghost" size="icon" className="h-8 w-8"><MoreHorizontal className="h-4 w-4"/></Button>
                  </TableCell>
                </TableRow>
               );
            })}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
