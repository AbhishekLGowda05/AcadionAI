import React from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ANNOUNCEMENTS } from "@/lib/mock-data/communication";
import { Megaphone, Plus, CalendarIcon, UserIcon } from "lucide-react";

export default function AnnouncementsPage() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Announcements</h1>
          <p className="text-muted-foreground mt-2">
            View and manage all system-wide and departmental announcements.
          </p>
        </div>
        <Button>
          <Plus className="mr-2 h-4 w-4" />
          Create Announcement
        </Button>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {ANNOUNCEMENTS.map((announcement) => (
          <Card key={announcement.id} className="flex flex-col justify-between">
            <div>
              <CardHeader className="pb-3 flex flex-row items-start justify-between">
                <div className="space-y-1 pr-4">
                  <CardTitle className="leading-tight text-lg">{announcement.title}</CardTitle>
                </div>
                <Badge variant={announcement.priority === 'High' ? 'destructive' : announcement.priority === 'Medium' ? 'default' : 'secondary'}>
                  {announcement.priority}
                </Badge>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">
                {announcement.content}
              </CardContent>
            </div>
            <CardFooter className="flex flex-col items-start gap-2 pt-4 border-t bg-muted/20">
              <div className="flex items-center text-xs text-muted-foreground gap-2">
                <CalendarIcon className="h-3 w-3" />
                <span>{announcement.date}</span>
              </div>
              <div className="flex items-center text-xs text-muted-foreground gap-2">
                <UserIcon className="h-3 w-3" />
                <span>{announcement.author}</span>
                <span className="ml-auto flex items-center">
                  <Badge variant="outline" className="text-[10px] py-0">{announcement.category}</Badge>
                </span>
              </div>
            </CardFooter>
          </Card>
        ))}
      </div>
    </div>
  );
}