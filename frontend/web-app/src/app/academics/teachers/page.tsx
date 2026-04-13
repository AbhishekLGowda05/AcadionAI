import React from "react";
import { getTeachers } from "@/lib/mock-data/academics";
import { Button } from "@/components/ui/button";
import { Plus, Search, UserCheck, Mail } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Avatar, AvatarImage, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export default async function TeachersPage() {
  const teachers = await getTeachers();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Teacher Directory</h1>
          <p className="text-muted-foreground mt-2">
            Manage academic staff profiles, department mappings, and subject specializations.
          </p>
        </div>
        <Button size="sm" className="h-9">
          <Plus className="mr-2 h-4 w-4" />
          Onboard Teacher
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-72">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search by name or department..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[300px]">Profile</TableHead>
              <TableHead>Department</TableHead>
              <TableHead>Assigned Subjects</TableHead>
              <TableHead className="text-right">Contact</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {teachers.map((teacher, i) => {
              const bgVariant = [
                "bg-blue-500/10 text-blue-600",
                "bg-emerald-500/10 text-emerald-600",
                "bg-purple-500/10 text-purple-600",
                "bg-rose-500/10 text-rose-600"
              ][i % 4];

              return (
              <TableRow key={teacher.id} className="hover:bg-muted/30 transition-colors">
                <TableCell>
                  <div className="flex items-center gap-4">
                    <Avatar className="h-10 w-10 border border-muted">
                      <AvatarImage src="" />
                      <AvatarFallback className={`font-semibold ${bgVariant}`}>
                        {teacher.name.split(" ").map((n) => n[0]).join("").substring(0, 2).replace('.', '')}
                      </AvatarFallback>
                    </Avatar>
                    <div className="flex flex-col">
                      <span className="font-semibold text-primary/90">{teacher.name}</span>
                      <span className="text-xs text-muted-foreground">{teacher.designation}</span>
                    </div>
                  </div>
                </TableCell>
                <TableCell className="font-medium text-foreground/80">{teacher.department}</TableCell>
                <TableCell>
                  <div className="flex gap-2 flex-wrap max-w-xs">
                    {teacher.subjects.map(sub => (
                      <Badge key={sub} variant="secondary" className="font-normal">{sub}</Badge>
                    ))}
                  </div>
                </TableCell>
                <TableCell className="text-right">
                  <Button variant="ghost" size="sm" className="h-8">
                    <Mail className="h-4 w-4 mr-2 text-muted-foreground" />
                    Mail
                  </Button>
                </TableCell>
              </TableRow>
            )})}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}