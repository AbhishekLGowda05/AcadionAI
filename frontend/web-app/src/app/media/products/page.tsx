import React from "react";
import { getProducts } from "@/lib/mock-data/media";
import { Button } from "@/components/ui/button";
import { Plus, Search, ShoppingCart, AlertCircle } from "lucide-react";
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

export default async function ProductsPage() {
  const products = await getProducts();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Campus Store</h1>
          <p className="text-muted-foreground mt-2">
            Manage inventory and pricing for uniforms, stationery, and publications.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Add Product
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search inventory..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">SKU</TableHead>
              <TableHead>Nomenclature</TableHead>
              <TableHead>Category</TableHead>
              <TableHead className="text-right">Price</TableHead>
              <TableHead className="text-right w-[120px]">Stock Level</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {products.map((prd) => {
               const lowStock = prd.stock < 10;
               return (
                <TableRow key={prd.id} className="hover:bg-muted/30 transition-colors">
                  <TableCell className="font-semibold text-muted-foreground"><ShoppingCart className="inline mr-1 h-3 w-3" />{prd.id}</TableCell>
                  <TableCell className="font-medium text-foreground">{prd.name}</TableCell>
                  <TableCell>
                    <Badge variant="outline" className="border-primary/20 text-primary bg-primary/5">{prd.category}</Badge>
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums font-semibold">${prd.price.toFixed(2)}</TableCell>
                  <TableCell className="text-right">
                    <span className={`font-mono font-medium flex items-center justify-end gap-1 ${lowStock ? 'text-destructive' : ''}`}>
                       {lowStock && <AlertCircle className="h-3 w-3" />}
                       {prd.stock}
                    </span>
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