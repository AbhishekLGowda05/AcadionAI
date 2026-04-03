import React from "react";
import { getDiscounts } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Search, Link } from "lucide-react";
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

export default async function StudentDiscountsPage() {
  const assignments = await getDiscounts(); // Using discounts logic context

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Scholarship Mappings</h1>
          <p className="text-muted-foreground mt-2">
            Active cross-references binding individuals to Global Discount rules.
          </p>
        </div>
        <Button size="sm">
          <Link className="mr-2 h-4 w-4" /> Map Scholarship
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search Individual..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Mapping ID</TableHead>
              <TableHead>Student Scope</TableHead>
              <TableHead>Discount Context</TableHead>
              <TableHead>Underlying Reason</TableHead>
              <TableHead className="text-right">Benefitted Value</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {assignments.map((asg) => (
              <TableRow key={`${asg.id}-map`} className="hover:bg-muted/30 transition-colors">
                <TableCell className="font-semibold text-muted-foreground">{asg.id}-MAP</TableCell>
                <TableCell className="font-medium text-foreground">{asg.student}</TableCell>
                <TableCell>
                   <Badge variant="outline" className="border-primary/20 text-primary">{asg.templateRule}</Badge>
                </TableCell>
                <TableCell className="text-muted-foreground text-sm">{asg.reason}</TableCell>
                <TableCell className="text-right font-mono tabular-nums font-semibold text-emerald-600 dark:text-emerald-500">${Math.abs(asg.impactedAmount).toFixed(2)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}