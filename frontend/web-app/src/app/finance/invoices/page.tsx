import React from "react";
import { getInvoices } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Plus, Search, FileText } from "lucide-react";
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

export default async function InvoicesPage() {
  const invoices = await getInvoices();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Invoices</h1>
          <p className="text-muted-foreground mt-2">
            Accounts receivable ledger tracking issued student and operational invoices.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Generate Invoice
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search invoice ID or target..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Invoice ID</TableHead>
              <TableHead>Target Entity</TableHead>
              <TableHead>Reference Note</TableHead>
              <TableHead>Date Issued</TableHead>
              <TableHead className="text-right">Amount (USD)</TableHead>
              <TableHead className="text-center w-[120px]">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {invoices.map((inv) => {
               const isPaid = inv.status === "Paid";
               const isPending = inv.status === "Pending";
               
               return (
                <TableRow key={inv.id} className="hover:bg-muted/30 transition-colors">
                  <TableCell className="font-medium text-primary"><FileText className="inline mr-1 h-3 w-3" />{inv.id}</TableCell>
                  <TableCell className="font-semibold">{inv.target}</TableCell>
                  <TableCell className="text-muted-foreground">{inv.reference}</TableCell>
                  <TableCell className="text-muted-foreground">{inv.date}</TableCell>
                  <TableCell className="text-right font-mono tabular-nums font-semibold">${inv.amount.toFixed(2)}</TableCell>
                  <TableCell className="text-center">
                    <Badge variant={isPaid ? "default" : isPending ? "secondary" : "destructive"}>
                      {inv.status}
                    </Badge>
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