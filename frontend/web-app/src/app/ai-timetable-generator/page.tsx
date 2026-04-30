import React from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Wand2, Download, RefreshCcw, Settings2, Sparkles } from "lucide-react";

export default function AITimetableGeneratorPage() {
  return (
    <div className="flex flex-col gap-6 max-w-5xl mx-auto">
      <div className="flex flex-col text-center items-center justify-center gap-4 py-8">
        <div className="inline-flex items-center justify-center p-3 bg-primary/10 rounded-2xl mb-2">
          <Wand2 className="h-8 w-8 text-primary" />
        </div>
        <div>
          <h1 className="text-4xl font-bold tracking-tight">AI Timetable Generator</h1>
          <p className="text-muted-foreground mt-2 max-w-2xl mx-auto">
            Harness the power of AI to automatically generate conflict-free schedules for classes, teachers, and resources.
          </p>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-3">
        <Card className="md:col-span-2 shadow-lg border-primary/20 relative overflow-hidden">
          <div className="absolute top-0 right-0 p-4 opacity-10">
            <Sparkles className="h-24 w-24" />
          </div>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <span className="bg-primary text-primary-foreground text-xs px-2 py-1 rounded-sm uppercase tracking-wider">Step 1</span>
              Configure Constraints
            </CardTitle>
            <CardDescription>Set up rules before generation</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium">Academic Term</label>
                <Input placeholder="e.g. Fall 2026" />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">Daily Slots</label>
                <Input type="number" placeholder="8" defaultValue={8} />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">Lunch Break Slot</label>
                <Input type="number" placeholder="4" defaultValue={4} />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">Max Consecutive Classes (Teacher)</label>
                <Input type="number" placeholder="3" defaultValue={3} />
              </div>
            </div>
            
            <div className="pt-4 space-y-2">
              <label className="text-sm font-medium">Active Data Sources</label>
              <div className="flex flex-wrap gap-2">
                <Badge variant="secondary">14 Subjects Linked</Badge>
                <Badge variant="secondary">24 Classes Linked</Badge>
                <Badge variant="secondary">56 Teachers Linked</Badge>
                <Badge variant="outline" className="border-primary/50 text-primary">+ Add Exclusion Rules</Badge>
              </div>
            </div>
          </CardContent>
          <CardFooter className="bg-muted/30 pt-6">
            <Button size="lg" className="w-full font-semibold shadow-md">
              <Wand2 className="mr-2 h-5 w-5" />
              Generate Timetable
            </Button>
          </CardFooter>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Generation History</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center justify-between p-3 border rounded-lg hover:bg-muted/50 transition-colors">
                <div className="space-y-1">
                  <p className="text-sm font-medium leading-none">Draft #4 - Fall</p>
                  <p className="text-xs text-muted-foreground">Generated 2 hrs ago</p>
                </div>
                <Button variant="ghost" size="icon"><Download className="h-4 w-4" /></Button>
              </div>
              <div className="flex items-center justify-between p-3 border rounded-lg hover:bg-muted/50 transition-colors">
                <div className="space-y-1">
                  <p className="text-sm font-medium leading-none">Draft #3 - Fall</p>
                  <p className="text-xs text-muted-foreground">Generated yesterday</p>
                </div>
                <Button variant="ghost" size="icon"><Download className="h-4 w-4" /></Button>
              </div>
            </CardContent>
          </Card>
          
          <Card className="bg-primary/5 border-primary/20">
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <Settings2 className="h-5 w-5 text-primary" />
                Advanced Engine
              </CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Our AI engine automatically resolves resource conflicts, prevents teacher double-booking, and optimizes room allocation recursively.
            </CardContent>
            <CardFooter>
              <Button variant="outline" className="w-full">View Engine Logs</Button>
            </CardFooter>
          </Card>
        </div>
      </div>
    </div>
  );
}