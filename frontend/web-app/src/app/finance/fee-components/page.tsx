import React from "react";
import { getFeeComponents } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Plus, Search, Puzzle } from "lucide-react";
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

export default async function FeeComponentsPage() {
  const components = await getFeeComponents();

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Fee Components</h1>
          <p className="text-muted-foreground mt-2">
            Base rules, recurring elements, and discrete financial blocks.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Create Component
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search component name..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Comp ID</TableHead>
              <TableHead>Nomenclature</TableHead>
              <TableHead>Category</TableHead>
              <TableHead className="text-right">Default Amount</TableHead>
              <TableHead className="text-center w-[120px]">Condition</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {components.map((comp) => (
              <TableRow key={comp.id} className="hover:bg-muted/30 transition-colors">
                <TableCell className="font-semibold text-muted-foreground"><Puzzle className="inline mr-2 h-3 w-3" />{comp.id}</TableCell>
                <TableCell className="font-medium text-primary">{comp.name}</TableCell>
                <TableCell className="text-muted-foreground">{comp.type}</TableCell>
                <TableCell className="text-right font-mono tabular-nums">${comp.defaultAmount.toFixed(2)}</TableCell>
                <TableCell className="text-center">
                  <Badge variant={comp.isMandatory ? "default" : "outline"} className={comp.isMandatory ? "bg-amber-500 hover:bg-amber-600 text-white" : ""}>
                    {comp.isMandatory ? "Mandatory" : "Optional"}
                  </Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}