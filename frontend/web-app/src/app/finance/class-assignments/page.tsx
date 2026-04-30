import React from "react";
import { getClassAssignments } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Link, Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export default async function ClassAssignmentsPage() {
  const assignments = await getClassAssignments();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Class Targets & Assignments</h1>
          <p className="text-muted-foreground mt-2">
            Bind generated Fee Templates dynamically to cohort targets.
          </p>
        </div>
        <Button size="sm">
          <Link className="mr-2 h-4 w-4" /> Assign Cohort
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search cohort strings..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Mapping ID</TableHead>
              <TableHead>Target Group</TableHead>
              <TableHead>Bound Template</TableHead>
              <TableHead>Active Term</TableHead>
              <TableHead className="text-right">Students Impacted</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {assignments.map((asg) => (
              <TableRow key={asg.id} className="hover:bg-muted/30 transition-colors">
                <TableCell className="font-medium text-muted-foreground">{asg.id}</TableCell>
                <TableCell className="font-semibold text-foreground">{asg.targetGroup}</TableCell>
                <TableCell>
                  <Badge variant="outline" className="border-primary/30 text-primary">{asg.template}</Badge>
                </TableCell>
                <TableCell className="text-muted-foreground">{asg.validTerm}</TableCell>
                <TableCell className="text-right font-mono font-medium">{asg.totalAssigned}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
