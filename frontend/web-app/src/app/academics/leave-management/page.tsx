import React from "react";
import { Card, CardHeader, CardContent, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CalendarDays, CheckCircle2, XCircle } from "lucide-react";

export default function LeaveManagementPage() {
  const leaves = [
    { applicant: "Dr. Arvind Patel", role: "Faculty", duration: "2 Days", reason: "Personal Event", status: "Pending" },
    { applicant: "Mrs. Sarah Smith", role: "Faculty", duration: "1 Day", reason: "Medical", status: "Approved" },
    { applicant: "Aarav Sharma", role: "Student", duration: "3 Days", reason: "Family Function", status: "Pending" },
  ];

  return (
    <div className="flex flex-col gap-6 w-full max-w-4xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Leave Requests</h1>
          <p className="text-muted-foreground mt-2">
            Review and approve ad-hoc leaves for staff and scholars.
          </p>
        </div>
      </div>

      <div className="grid gap-4">
        {leaves.map((leave, i) => (
          <Card key={i} className="shadow-sm border-border">
            <CardContent className="p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
              <div className="flex items-start gap-4">
                 <div className="flex bg-primary/10 rounded-full h-10 w-10 items-center justify-center shrink-0">
                    <CalendarDays className="h-5 w-5 text-primary" />
                 </div>
                 <div>
                    <h3 className="font-semibold text-foreground">{leave.applicant}</h3>
                    <div className="flex items-center gap-2 mt-1">
                      <Badge variant="outline" className="text-xs">{leave.role}</Badge>
                      <span className="text-xs text-muted-foreground">• {leave.duration} Duration</span>
                    </div>
                    <p className="text-sm mt-2 font-medium">Reason: <span className="text-muted-foreground font-normal">{leave.reason}</span></p>
                 </div>
              </div>

              <div className="flex items-center gap-2">
                 {leave.status === "Pending" ? (
                   <>
                     <Button variant="outline" className="text-emerald-600 border-emerald-500/30 hover:bg-emerald-500/10">Approve</Button>
                     <Button variant="outline" className="text-rose-600 border-rose-500/30 hover:bg-rose-500/10">Reject</Button>
                   </>
                 ) : (
                   <span className="flex items-center text-emerald-600 text-sm font-semibold bg-emerald-500/10 px-3 py-1 rounded-full">
                     <CheckCircle2 className="h-4 w-4 mr-1" /> Approved
                   </span>
                 )}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
