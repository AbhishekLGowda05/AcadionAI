import React from "react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Wallet, TrendingUp, TrendingDown, RefreshCcw } from "lucide-react";
import { getInvoices, getVouchers } from "@/lib/mock-data/finance";

export default async function BudgetPage() {
  const invoices = await getInvoices();
  const vouchers = await getVouchers();

  const totalIn = invoices.filter(i => i.status === "Paid").reduce((acc, val) => acc + val.amount, 0);
  const totalOut = vouchers.filter(v => v.status === "Paid").reduce((acc, val) => acc + val.amount, 0);
  
  const rawBalance = 250000 + totalIn - totalOut; // Seeded initial budget + flow

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Operating Budget</h1>
          <p className="text-muted-foreground mt-2">
            High-level cashflow statistics and allocated expenditure monitoring.
          </p>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-3">
        <Card className="shadow-md bg-gradient-to-br from-primary/10 to-transparent border-primary/20">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Net Operating Balance</CardTitle>
            <Wallet className="h-4 w-4 text-primary" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-primary font-mono">${rawBalance.toLocaleString()}</div>
            <p className="text-xs text-muted-foreground mt-1 flex items-center gap-1">
              Active Liquid Cycle
            </p>
          </CardContent>
        </Card>

        <Card className="shadow-sm border-border">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Recognized Revenue</CardTitle>
            <TrendingUp className="h-4 w-4 text-emerald-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-emerald-600 font-mono">+${totalIn.toLocaleString()}</div>
            <p className="text-xs text-muted-foreground mt-1">Current term receivables</p>
          </CardContent>
        </Card>

        <Card className="shadow-sm border-border">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Disbursed Expenditure</CardTitle>
            <TrendingDown className="h-4 w-4 text-destructive" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-destructive font-mono">-${totalOut.toLocaleString()}</div>
            <p className="text-xs text-muted-foreground mt-1 text-destructive/80">Pending: $15,400.00</p>
          </CardContent>
        </Card>
      </div>
      
      <div className="grid gap-6 md:grid-cols-2">
         {/* Department Budgets placeholder */}
         <Card className="shadow-sm">
           <CardHeader>
             <CardTitle>Departmental Allocations</CardTitle>
             <CardDescription>Fiscal year bounds</CardDescription>
           </CardHeader>
           <CardContent>
             <div className="space-y-4">
                {["Academics", "IT Support", "Transport"].map((d, i) => (
                  <div key={i} className="space-y-1">
                    <div className="flex items-center justify-between text-sm">
                       <span className="font-medium">{d}</span>
                       <span className="tabular-nums text-muted-foreground">30% Exhausted</span>
                    </div>
                    <div className="w-full bg-muted rounded-full h-2">
                       <div className="bg-primary h-2 rounded-full" style={{ width: `${(i+1)*25}%` }}></div>
                    </div>
                  </div>
                ))}
             </div>
           </CardContent>
         </Card>
      </div>
    </div>
  );
}
