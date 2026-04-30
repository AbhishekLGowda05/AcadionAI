import React from "react";
import { Card, CardHeader, CardContent, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { CheckSquare, Circle, AlertCircle, Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";

export default function TaskManagerPage() {
  const tasks = [
    { title: "Review Physics Mid-Term Syllabi", dueDate: "Tomorrow", priority: "High", status: "Pending" },
    { title: "Approve 10th Grade Robotics Outing", dueDate: "In 2 Days", priority: "Medium", status: "In Progress" },
    { title: "Upload Commerce grades to Portal", dueDate: "Next Week", priority: "High", status: "Pending" },
    { title: "Schedule HOD Meeting for Term 1", dueDate: "Yesterday", priority: "Low", status: "Completed" },
  ];

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl">
       <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Task Manager</h1>
          <p className="text-muted-foreground mt-2">
            Organize administrative responsibilities and reminders.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Add Task
        </Button>
      </div>

      <div className="grid gap-3">
        {tasks.map((task, i) => (
           <Card key={i} className={`shadow-sm border-border hover:shadow-md transition-shadow ${task.status === "Completed" ? "opacity-60" : ""}`}>
             <CardContent className="p-4 flex sm:flex-row flex-col justify-between items-start sm:items-center gap-4">
                <div className="flex items-start gap-4">
                  {task.status === "Completed" ? (
                    <CheckSquare className="h-6 w-6 text-emerald-500 shrink-0 mt-1" />
                  ) : (
                    <Circle className="h-6 w-6 text-muted-foreground shrink-0 mt-1" />
                  )}
                  <div>
                    <h3 className={`font-semibold text-lg ${task.status === "Completed" ? "line-through text-muted-foreground" : "text-foreground"}`}>
                      {task.title}
                    </h3>
                    <div className="flex items-center gap-2 mt-1">
                      <Badge variant="outline" className="text-xs bg-muted/20">{task.dueDate}</Badge>
                      {task.priority === "High" && <span className="flex items-center text-xs text-rose-500 font-medium"><AlertCircle className="h-3 w-3 mr-1" /> High Priority</span>}
                    </div>
                  </div>
                </div>

                {task.status !== "Completed" && (
                   <Button variant="ghost" className="shrink-0 text-muted-foreground hover:text-primary">Mark Done</Button>
                )}
             </CardContent>
           </Card>
        ))}
      </div>
    </div>
  );
}
