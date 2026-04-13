import React from "react";
import { getDiscounts } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Plus, Search, Tag } from "lucide-react";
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

export default async function DiscountPage() {
  const discounts = await getDiscounts();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Global Discounts</h1>
          <p className="text-muted-foreground mt-2">
            Broad scholarship rules and flat discount mechanisms available for assignment.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Create Discount Rule
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search rule title..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Rule ID</TableHead>
              <TableHead>Template Strategy</TableHead>
              <TableHead>Description</TableHead>
              <TableHead className="text-right">Deduction Weight</TableHead>
              <TableHead className="text-center w-[120px]">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {discounts.map((dis) => (
              <TableRow key={dis.id} className="hover:bg-muted/30 transition-colors">
                <TableCell className="font-semibold text-muted-foreground"><Tag className="inline mr-1 h-3 w-3" />{dis.id}</TableCell>
                <TableCell className="font-medium text-foreground">{dis.templateRule}</TableCell>
                <TableCell className="text-muted-foreground text-sm">{dis.reason}</TableCell>
                <TableCell className="text-right font-mono tabular-nums font-semibold text-emerald-600 dark:text-emerald-500">${Math.abs(dis.impactedAmount).toFixed(2)}</TableCell>
                <TableCell className="text-center">
                  <Badge variant={dis.status === "Active" ? "default" : "secondary"}>{dis.status}</Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
