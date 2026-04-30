import React from "react";
import { getSubjects } from "@/lib/mock-data/academics";
import { Button } from "@/components/ui/button";
import { Plus, Search, BookOpen } from "lucide-react";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";

export default async function SubjectsPage() {
  // Simulating Server-Side asynchronous data fetching! The loading.tsx will inherently wrap this!
  const subjects = await getSubjects();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Subjects Master</h1>
          <p className="text-muted-foreground mt-2">
            Manage academic curriculum, credit structures, and subject codes.
          </p>
        </div>
        <Button size="sm" className="h-9">
          <Plus className="mr-2 h-4 w-4" />
          Add Subject
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-72">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search subjects..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[100px]">Code</TableHead>
              <TableHead>Subject Name</TableHead>
              <TableHead>Department</TableHead>
              <TableHead className="text-right">Credits</TableHead>
              <TableHead className="text-right">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {subjects.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5} className="text-center py-6 text-muted-foreground">
                  No subjects found.
                </TableCell>
              </TableRow>
            ) : (
              subjects.map((subject) => (
                <TableRow key={subject.id} className="hover:bg-muted/30 transition-colors">
                  <TableCell className="font-medium text-primary">{subject.code}</TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2">
                       <BookOpen className="h-4 w-4 text-muted-foreground/60" />
                       {subject.name}
                    </div>
                  </TableCell>
                  <TableCell>{subject.department}</TableCell>
                  <TableCell className="text-right">{subject.credits}</TableCell>
                  <TableCell className="text-right">
                    <Badge variant={subject.status === "Active" ? "default" : "secondary"}>
                      {subject.status}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}