import React from "react";
import { Card, CardHeader, CardContent, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Users, Code, Trophy, Paintbrush, BookOpen, Music } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function ClubsActivitiesPage() {
  const clubs = [
    { title: "Robotics Society", category: "STEM", members: 45, icon: Code, color: "bg-blue-500" },
    { title: "Fine Arts Club", category: "Arts", members: 32, icon: Paintbrush, color: "bg-purple-500" },
    { title: "Literary Guild", category: "Academics", members: 28, icon: BookOpen, color: "bg-emerald-500" },
    { title: "Varsity Athletics", category: "Sports", members: 89, icon: Trophy, color: "bg-amber-500" },
    { title: "Symphony Band", category: "Cultural", members: 56, icon: Music, color: "bg-rose-500" },
  ];

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Clubs & Activities</h1>
          <p className="text-muted-foreground mt-2">
            Oversee extracurricular memberships, faculties, and operations.
          </p>
        </div>
        <Button size="sm">Create Club</Button>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        {clubs.map((club, i) => {
          const Icon = club.icon;
          return (
            <Card key={i} className="shadow-sm border-border">
              <div className={`h-2 w-full ${club.color}`} />
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                 <div className="flex items-center gap-3">
                   <div className={`h-10 w-10 rounded-full flex items-center justify-center ${club.color}/10`}>
                      <Icon className={`h-5 w-5 ${club.color.replace('bg-', 'text-')}`} />
                   </div>
                   <div>
                     <CardTitle className="text-lg">{club.title}</CardTitle>
                     <CardDescription>{club.category}</CardDescription>
                   </div>
                 </div>
              </CardHeader>
              <CardContent className="pt-4">
                 <div className="flex justify-between items-center bg-muted/30 p-3 rounded-lg">
                    <span className="text-sm text-muted-foreground flex items-center gap-2">
                      <Users className="h-4 w-4" /> Enrolled Members
                    </span>
                    <span className="font-semibold text-lg">{club.members}</span>
                 </div>
                 <Button variant="outline" className="w-full mt-4">Manage Roster</Button>
              </CardContent>
            </Card>
          )
        })}
      </div>
    </div>
  );
}
