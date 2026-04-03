import React from "react";
import { Card, CardHeader, CardContent, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Award, Star } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function AchievementsPage() {
  const achievements = [
    { name: "Aarav Sharma", title: "National Science Olympiad Winner", date: "Oct 2026", type: "Academic", level: "National" },
    { name: "Varsity Team", title: "State Football Championship", date: "Nov 2026", type: "Sports", level: "State" },
    { name: "Priya Patel", title: "Inter-School Debate Best Speaker", date: "Dec 2026", type: "Extra-Curricular", level: "District" },
  ];

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Scholar Achievements</h1>
          <p className="text-muted-foreground mt-2">
            Showcase and catalog notable awards and recognitions.
          </p>
        </div>
        <Button size="sm">Register Award</Button>
      </div>

      <div className="grid gap-4">
        {achievements.map((ach, i) => (
          <Card key={i} className="shadow-sm border-border flex flex-col sm:flex-row items-start sm:items-center justify-between p-4 gap-4 hover:bg-muted/10 transition-colors">
            <div className="flex gap-4 items-center">
              <div className="h-12 w-12 rounded-full bg-amber-500/10 flex items-center justify-center">
                <Award className="h-6 w-6 text-amber-500" />
              </div>
              <div>
                <h3 className="font-bold text-lg">{ach.title}</h3>
                <p className="text-sm text-primary flex items-center gap-1 font-medium mt-1">
                  <Star className="h-3 w-3" /> {ach.name}
                </p>
              </div>
            </div>
            
            <div className="flex items-center gap-4 flex-wrap">
               <span className="text-sm text-muted-foreground">{ach.date}</span>
               <Badge className="bg-primary/10 text-primary hover:bg-primary/20">{ach.type}</Badge>
               <Badge variant="outline">{ach.level}</Badge>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}