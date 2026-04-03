import React from "react";
import { getClasses } from "@/lib/mock-data/academics";
import { Button } from "@/components/ui/button";
import { Plus, Users, Search, DoorOpen, GraduationCap } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default async function ClassesPage() {
  const classRecords = await getClasses();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Class Allocations</h1>
          <p className="text-muted-foreground mt-2">
            View actively mapped classes, teachers, and student capacities.
          </p>
        </div>
        <Button size="sm" className="h-9">
          <Plus className="mr-2 h-4 w-4" />
          Assign Class
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-72">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search grades or sections..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        {classRecords.map((c, i) => {
          // Dynamic edge coloring analogous to our colourful events board
          const colorClasses = [
            "bg-blue-500", "bg-emerald-500", "bg-purple-500", "bg-amber-500", "bg-rose-500"
          ];
          const edgeColor = colorClasses[i % colorClasses.length];

          return (
            <Card key={c.id} className="relative overflow-hidden shadow-sm hover:shadow-md transition-shadow group">
              <div className={`absolute left-0 top-0 bottom-0 w-1 ${edgeColor}`} />
              <CardHeader className="pl-6 pb-2">
                <div className="flex justify-between items-start">
                  <div>
                    <CardTitle className="text-2xl flex items-center gap-2">
                      {c.grade}
                      <Badge variant="outline" className={`ml-2 text-primary border-primary/20 bg-primary/5 rounded-sm`}>
                        Section {c.section}
                      </Badge>
                    </CardTitle>
                    <CardDescription className="flex items-center gap-2 mt-2 font-medium">
                      <GraduationCap className="h-4 w-4 text-muted-foreground" />
                      Class Teacher: <span className="text-foreground">{c.classTeacher}</span>
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="pl-6 pt-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="flex flex-col space-y-1 p-3 bg-muted/40 rounded-md">
                    <span className="text-xs text-muted-foreground flex items-center gap-1"><Users className="h-3 w-3" /> Strength</span>
                    <span className="font-semibold text-lg">{c.strength} <span className="text-sm font-normal text-muted-foreground">Students</span></span>
                  </div>
                  <div className="flex flex-col space-y-1 p-3 bg-muted/40 rounded-md">
                    <span className="text-xs text-muted-foreground flex items-center gap-1"><DoorOpen className="h-3 w-3" /> Room</span>
                    <span className="font-semibold text-lg">{c.room}</span>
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