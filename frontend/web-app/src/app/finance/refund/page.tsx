import React from "react";
import { getRefunds } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Search, RotateCcw } from "lucide-react";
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

export default async function RefundsPage() {
  const refunds = await getRefunds();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Refund Claims</h1>
          <p className="text-muted-foreground mt-2">
            Disbursements triggered by dropouts, security deposits, or double payments.
          </p>
        </div>
        <Button size="sm" variant="destructive">
          Process Batch
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search student name or claim..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Claim ID</TableHead>
              <TableHead>Student Node</TableHead>
              <TableHead>Context Rule</TableHead>
              <TableHead>Trigger Reason</TableHead>
              <TableHead className="text-right">Return Liability</TableHead>
              <TableHead className="text-center w-[120px]">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {refunds.map((ref) => (
              <TableRow key={ref.id} className="hover:bg-muted/30 transition-colors">
                <TableCell className="font-semibold text-destructive"><RotateCcw className="inline mr-1 h-3 w-3" />{ref.id}</TableCell>
                <TableCell className="font-medium text-foreground">{ref.student}</TableCell>
                <TableCell className="text-muted-foreground text-sm">{ref.templateRule}</TableCell>
                <TableCell className="text-muted-foreground text-sm">{ref.reason}</TableCell>
                <TableCell className="text-right font-mono tabular-nums font-semibold text-rose-600 dark:text-rose-500">${ref.impactedAmount.toFixed(2)}</TableCell>
                <TableCell className="text-center">
                  <Badge variant={ref.status === "Pending" ? "destructive" : "secondary"}>{ref.status}</Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
