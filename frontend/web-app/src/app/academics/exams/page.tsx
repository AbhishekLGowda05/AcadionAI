import React from "react";
import { getExams } from "@/lib/mock-data/academics";
import { Button } from "@/components/ui/button";
import { Plus, Search, CalendarPlus, FileText } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default async function ExamsPage() {
  const exams = await getExams();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Examination Planner</h1>
          <p className="text-muted-foreground mt-2">
            Schedule terms, generate admit cards, and review examination states.
          </p>
        </div>
        <Button size="sm" className="h-9">
          <CalendarPlus className="mr-2 h-4 w-4" />
          Schedule Exam
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-72">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search examinations..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        {exams.map((exam, i) => {
          const colorClasses = [
            "bg-blue-500", "bg-emerald-500", "bg-purple-500", "bg-amber-500"
          ];
          const edgeColor = colorClasses[i % colorClasses.length];

          return (
            <Card key={exam.id} className="relative overflow-hidden shadow-sm hover:shadow-md transition-all group border border-border">
              <div className={`absolute top-0 left-0 right-0 h-1 ${edgeColor}`} />
              <CardHeader className="pt-6 pb-2">
                <div className="flex justify-between items-start">
                  <div>
                    <CardTitle className="text-xl flex items-center gap-2">
                      <FileText className="h-5 w-5 text-muted-foreground" />
                      {exam.name}
                    </CardTitle>
                    <CardDescription className="mt-1 font-medium">
                      Term: <span className="text-foreground">{exam.term}</span>
                    </CardDescription>
                  </div>
                  <Badge variant={exam.status === "Scheduled" ? "default" : exam.status === "Completed" ? "secondary" : "outline"} className="shrink-0">
                    {exam.status}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="pt-4">
                <div className="flex flex-col gap-2">
                  <div className="flex justify-between text-sm bg-muted/30 px-3 py-2 rounded-md">
                    <span className="text-muted-foreground">Start Date</span>
                    <span className="font-medium text-foreground">{exam.startDate}</span>
                  </div>
                  <div className="flex justify-between text-sm bg-muted/30 px-3 py-2 rounded-md">
                    <span className="text-muted-foreground">End Date</span>
                    <span className="font-medium text-foreground">{exam.endDate}</span>
                  </div>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}