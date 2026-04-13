import React from "react";
import { getStaffAttendance } from "@/lib/mock-data/hr";
import { Button } from "@/components/ui/button";
import { Calendar, Search } from "lucide-react";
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

export default async function StaffAttendancePage() {
  const attendance = await getStaffAttendance();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Attendance Logs</h1>
          <p className="text-muted-foreground mt-2">
            Swipe machine ingestions mapping to daily punch-times.
          </p>
        </div>
        <div className="flex gap-2">
           <Button variant="outline" size="sm">
             <Calendar className="mr-2 h-4 w-4" /> Pick Date
           </Button>
           <Button size="sm">Export Timesheet</Button>
        </div>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search Employee ID..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="rounded-md border border-border shadow-sm overflow-hidden bg-card">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="w-[120px]">Employee ID</TableHead>
              <TableHead>Date</TableHead>
              <TableHead className="text-right">Time In</TableHead>
              <TableHead className="text-right">Time Out</TableHead>
              <TableHead className="text-center w-[120px]">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {attendance.map((log) => {
               const isPresent = log.status === "Present";
               const isLate = log.status === "Late";
               
               return (
                <TableRow key={`${log.id}-${log.date}`} className="hover:bg-muted/30 transition-colors">
                  <TableCell className="font-semibold text-primary">{log.id}</TableCell>
                  <TableCell className="text-muted-foreground">{log.date}</TableCell>
                  <TableCell className="text-right font-mono text-sm">{log.timeIn}</TableCell>
                  <TableCell className="text-right font-mono text-sm">{log.timeOut}</TableCell>
                  <TableCell className="text-center">
                    <Badge variant={isPresent ? "default" : isLate ? "secondary" : "destructive"}>
                      {log.status}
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
