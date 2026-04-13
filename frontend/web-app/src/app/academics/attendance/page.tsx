import React from "react";
import { getStudents } from "@/lib/mock-data/academics";
import { Button } from "@/components/ui/button";
import { CheckCircle2, XCircle, Clock, Search, ExternalLink } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default async function AttendancePage() {
  const students = await getStudents(); 

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Attendance Register</h1>
          <p className="text-muted-foreground mt-2">
            Record and supervise daily scholar attendances and late marks.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" className="h-9">Generate Report</Button>
          <Button size="sm" className="h-9">Mark Bulk Present</Button>
        </div>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Filter by Student or Roll No..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="grid gap-3">
        {students.map((student, i) => (
           <Card key={student.id} className="border-border shadow-sm flex items-center justify-between p-4 flex-wrap gap-4">
              <div className="flex items-center gap-4">
                 <div className="bg-primary/10 text-primary font-bold h-10 w-10 flex items-center justify-center rounded-full">
                   {student.name.substring(0,2).toUpperCase()}
                 </div>
                 <div>
                   <h3 className="font-semibold">{student.name}</h3>
                   <div className="flex gap-2 text-sm text-muted-foreground">
                      <span>{student.rollNo}</span>
                      <span>•</span>
                      <span>{student.grade} - {student.section}</span>
                   </div>
                 </div>
              </div>
              
              <div className="flex gap-2 items-center">
                 <Button variant="outline" className="text-emerald-600 border-emerald-500/30 bg-emerald-500/5 hover:bg-emerald-500/10">
                   <CheckCircle2 className="h-4 w-4 mr-2" /> Present
                 </Button>
                 <Button variant="outline" className="text-amber-600 border-amber-500/30 bg-amber-500/5 hover:bg-amber-500/10">
                   <Clock className="h-4 w-4 mr-2" /> Late
                 </Button>
                 <Button variant="outline" className="text-rose-600 border-rose-500/30 bg-rose-500/5 hover:bg-rose-500/10">
                   <XCircle className="h-4 w-4 mr-2" /> Absent
                 </Button>
                 <Button variant="ghost" size="icon"><ExternalLink className="h-4 w-4" /></Button>
              </div>
           </Card>
        ))}
      </div>
    </div>
  );
}