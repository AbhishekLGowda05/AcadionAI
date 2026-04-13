import React from "react";
import { getStudentOverrides } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Search, PenLine } from "lucide-react";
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

export default async function StudentOverridesPage() {
  const overrides = await getStudentOverrides();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Manual Overrides</h1>
          <p className="text-muted-foreground mt-2">
            Individualized fee structures circumventing class-wide templates.
          </p>
        </div>
        <Button size="sm">
           Initiate Override
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search student target..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Record</TableHead>
              <TableHead>Student Identity</TableHead>
              <TableHead>Overridden Component</TableHead>
              <TableHead>Administrative Note</TableHead>
              <TableHead className="text-right">Value Delta</TableHead>
              <TableHead className="text-center w-[120px]">State</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {overrides.map((ovr) => (
              <TableRow key={ovr.id} className="hover:bg-muted/30 transition-colors">
                <TableCell className="font-semibold text-amber-500"><PenLine className="inline mr-1 h-3 w-3" />{ovr.id}</TableCell>
                <TableCell className="font-medium text-foreground">{ovr.student}</TableCell>
                <TableCell>
                   <Badge variant="outline" className="border-amber-500/30 text-amber-600">{ovr.templateRule}</Badge>
                </TableCell>
                <TableCell className="text-muted-foreground text-sm">{ovr.reason}</TableCell>
                <TableCell className="text-right font-mono tabular-nums font-semibold">${ovr.impactedAmount.toFixed(2)}</TableCell>
                <TableCell className="text-center">
                  <Badge variant={ovr.status === "Active" ? "default" : "secondary"}>{ovr.status}</Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
