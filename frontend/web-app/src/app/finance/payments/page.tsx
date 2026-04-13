import React from "react";
import { getPayments } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Search, CreditCard, Download } from "lucide-react";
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

export default async function PaymentsPage() {
  const payments = await getPayments();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Payments Register</h1>
          <p className="text-muted-foreground mt-2">
            Completed transactions referencing cleared invoices.
          </p>
        </div>
        <Button size="sm" variant="outline">
          <Download className="mr-2 h-4 w-4" /> Export Ledger
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search payment ID or reference..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Payment ID</TableHead>
              <TableHead>Target Entity</TableHead>
              <TableHead>Invoice Ref</TableHead>
              <TableHead>Clearance Date</TableHead>
              <TableHead className="text-right">Processed Amount</TableHead>
              <TableHead className="text-center w-[120px]">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {payments.map((pay) => (
              <TableRow key={pay.id} className="hover:bg-muted/30 transition-colors">
                <TableCell className="font-medium text-emerald-600 dark:text-emerald-500"><CreditCard className="inline mr-1 h-3 w-3" />{pay.id}</TableCell>
                <TableCell className="font-semibold">{pay.target}</TableCell>
                <TableCell className="text-muted-foreground">{pay.reference}</TableCell>
                <TableCell className="text-muted-foreground">{pay.date}</TableCell>
                <TableCell className="text-right font-mono tabular-nums font-semibold text-emerald-600 dark:text-emerald-500">+${pay.amount.toFixed(2)}</TableCell>
                <TableCell className="text-center">
                  <Badge className="bg-emerald-500 hover:bg-emerald-600 dark:text-white">Cleared</Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}