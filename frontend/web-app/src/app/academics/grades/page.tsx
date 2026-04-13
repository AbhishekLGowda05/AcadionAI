import React from "react";
import { getGrades } from "@/lib/mock-data/academics";
import { Button } from "@/components/ui/button";
import { Download, Search, CheckCircle2 } from "lucide-react";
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

export default async function GradesPage() {
  const grades = await getGrades();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Student Grades & Marks</h1>
          <p className="text-muted-foreground mt-2">
            Review detailed subject-wise scoring metrics for registered scholars.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" className="h-9">
            <Download className="mr-2 h-4 w-4" />
            Export Marks
          </Button>
          <Button size="sm" className="h-9">
            <CheckCircle2 className="mr-2 h-4 w-4" />
            Publish All
          </Button>
        </div>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search Roll Number, Name, or Subject..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[150px]">Student ID</TableHead>
              <TableHead>Subject</TableHead>
              <TableHead className="text-right">Score</TableHead>
              <TableHead className="text-right">Max Score</TableHead>
              <TableHead className="text-center w-[120px]">Final Grade</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {grades.map((g) => {
              // Styling badge based on grade letter
              let gradeVariant: "default" | "secondary" | "destructive" | "outline" = "secondary";
              if (g.grade.includes('A')) gradeVariant = "default";
              if (g.grade.includes('C') || g.grade.includes('D') || g.grade.includes('F')) gradeVariant = "destructive";

              return (
              <TableRow key={g.id} className="hover:bg-muted/30 transition-colors">
                <TableCell className="font-semibold text-primary">{g.studentId}</TableCell>
                <TableCell className="font-medium text-foreground/80">{g.subject}</TableCell>
                <TableCell className="text-right tabular-nums">{g.score}</TableCell>
                <TableCell className="text-right tabular-nums text-muted-foreground">{g.maxScore}</TableCell>
                <TableCell className="text-center">
                  <Badge variant={gradeVariant} className="px-3">
                    {g.grade}
                  </Badge>
                </TableCell>
              </TableRow>
            )})}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}