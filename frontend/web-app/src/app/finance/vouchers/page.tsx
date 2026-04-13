import React from "react";
import { getVouchers } from "@/lib/mock-data/finance";
import { Button } from "@/components/ui/button";
import { Plus, Search, Receipt } from "lucide-react";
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

export default async function VouchersPage() {
  const vouchers = await getVouchers();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Expense Vouchers</h1>
          <p className="text-muted-foreground mt-2">
            Track outbound accounts payable, operational costs, and procurements.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Raise Voucher
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search vendor or voucher ID..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Voucher No.</TableHead>
              <TableHead>Vendor Target</TableHead>
              <TableHead>Cost Center</TableHead>
              <TableHead>Date Submitted</TableHead>
              <TableHead className="text-right">Expense Amount</TableHead>
              <TableHead className="text-center w-[120px]">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {vouchers.map((vou) => {
               const isPaid = vou.status === "Paid";
               
               return (
                <TableRow key={vou.id} className="hover:bg-muted/30 transition-colors">
                  <TableCell className="font-medium text-destructive"><Receipt className="inline mr-1 h-3 w-3" />{vou.id}</TableCell>
                  <TableCell className="font-semibold">{vou.target}</TableCell>
                  <TableCell className="text-muted-foreground">{vou.reference}</TableCell>
                  <TableCell className="text-muted-foreground">{vou.date}</TableCell>
                  <TableCell className="text-right font-mono tabular-nums font-semibold text-destructive">-${vou.amount.toFixed(2)}</TableCell>
                  <TableCell className="text-center">
                    <Badge variant={isPaid ? "default" : "secondary"}>
                      {vou.status}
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