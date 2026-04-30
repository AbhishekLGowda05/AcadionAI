import React from 'react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Plus, MapPin, Clock, CalendarDays } from "lucide-react";
import { EVENTS } from "@/lib/mock-data/communication";

export default function EventsPage() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Events Planner</h1>
          <p className="text-muted-foreground mt-2">
            Schedule and manage all upcoming school events.
          </p>
        </div>
        <Button>
          <Plus className="mr-2 h-4 w-4" />
          Add Event
        </Button>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {EVENTS.map((event, i) => {
          // Dynamic colors based on index for colorful variety like the screenshot!
          const colorClasses = [
            "bg-emerald-500", 
            "bg-purple-500", 
            "bg-rose-500", 
            "bg-blue-500", 
            "bg-amber-500"
          ];
          const topBorderColor = colorClasses[i % colorClasses.length];

          return (
          <Card key={event.id} className="overflow-hidden shadow-sm hover:shadow-md transition-all border-none ring-1 ring-border">
            <div className={`h-2 w-full ${topBorderColor}`} />
            <CardHeader className="flex flex-col items-start gap-4 pb-2">
              <div className="flex w-full items-start justify-between">
                <div className={`flex items-center justify-center h-12 w-12 rounded-full ${topBorderColor}/10`}>
                  <CalendarDays className={`h-6 w-6 ${topBorderColor.replace('bg-', 'text-')}`} />
                </div>
                <Badge variant={event.status === 'Upcoming' ? 'default' : 'secondary'} className="shrink-0 rounded-full px-3">
                  {event.status}
                </Badge>
              </div>
              <div>
                <CardTitle className="text-xl">{event.name}</CardTitle>
                <CardDescription className="flex items-center gap-2 mt-1">
                  <span>Organized by:</span>
                  <Badge variant="outline" className="text-xs">{event.organizer}</Badge>
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              <div className="flex flex-col sm:flex-row gap-6 mt-2">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10">
                    <CalendarDays className="h-5 w-5 text-primary" />
                  </div>
                  <div className="space-y-1">
                    <p className="text-sm font-medium leading-none">Date</p>
                    <p className="text-sm text-muted-foreground">{event.date}</p>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10">
                    <Clock className="h-5 w-5 text-primary" />
                  </div>
                  <div className="space-y-1">
                    <p className="text-sm font-medium leading-none">Time</p>
                    <p className="text-sm text-muted-foreground">{event.time}</p>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10">
                    <MapPin className="h-5 w-5 text-primary" />
                  </div>
                  <div className="space-y-1">
                    <p className="text-sm font-medium leading-none">Venue</p>
                    <p className="text-sm text-muted-foreground">{event.venue}</p>
                  </div>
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