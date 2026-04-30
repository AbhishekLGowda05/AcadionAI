import React from "react";
import { getWallMemos } from "@/lib/mock-data/hr";
import { Button } from "@/components/ui/button";
import { Megaphone, MessageSquarePlus } from "lucide-react";
import { Card, CardHeader, CardContent, CardTitle, CardDescription } from "@/components/ui/card";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";

export default async function StaffWallPage() {
  const memos = await getWallMemos();

  return (
    <div className="flex flex-col gap-6 w-full max-w-4xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Staff Wall</h1>
          <p className="text-muted-foreground mt-2">
            Internal organization-wide noticeboard and HR memos.
          </p>
        </div>
        <Button size="sm">
          <MessageSquarePlus className="mr-2 h-4 w-4" /> Post Memo
        </Button>
      </div>

      <div className="flex flex-col gap-4">
        {memos.map((memo, i) => (
           <Card key={memo.id} className="shadow-sm border-border border-l-4 border-l-primary hover:bg-muted/5 transition-colors">
              <CardContent className="p-5">
                 <div className="flex gap-4">
                    <Avatar className="h-12 w-12 border border-muted-foreground/20">
                      <AvatarFallback className="bg-primary/5 text-primary font-bold">
                        {memo.author.substring(0, 2)}
                      </AvatarFallback>
                    </Avatar>
                    <div className="flex-1">
                       <div className="flex justify-between items-start">
                         <div>
                            <h3 className="font-bold text-lg leading-none">{memo.author}</h3>
                            <p className="text-sm text-muted-foreground mt-1">{memo.role} • To: {memo.department}</p>
                         </div>
                         <span className="text-xs text-muted-foreground/70">{memo.time}</span>
                       </div>
                       
                       <div className="mt-4 text-foreground/90 bg-muted/30 p-3 rounded-md border border-border/50 text-sm leading-relaxed">
                          {memo.content}
                       </div>
                    </div>
                 </div>
              </CardContent>
           </Card>
        ))}
      </div>
    </div>
  );
}