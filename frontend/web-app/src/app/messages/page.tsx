import React from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Search } from "lucide-react";
import { MESSAGES } from "@/lib/mock-data/communication";

export default function MessagesPage() {
  return (
    <div className="flex flex-col h-[calc(100vh-8rem)] gap-4">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Messages</h1>
        <p className="text-muted-foreground mt-2">
          Your communications center.
        </p>
      </div>

      <Card className="flex flex-1 flex-col md:flex-row overflow-hidden border-border mt-4">
        {/* Sidebar for message list */}
        <div className="w-full md:w-1/3 lg:w-80 border-r flex flex-col">
          <div className="p-4 border-b">
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                type="search"
                placeholder="Search messages..."
                className="pl-8 bg-muted/40"
              />
            </div>
          </div>
          <div className="flex-1 overflow-y-auto">
            {MESSAGES.map((msg) => (
              <div 
                key={msg.id} 
                className={`p-4 border-b cursor-pointer hover:bg-muted/50 transition-colors ${msg.unread ? 'bg-primary/5' : ''}`}
              >
                <div className="flex items-start gap-4">
                  <Avatar>
                    <AvatarFallback className={msg.unread ? 'bg-primary text-primary-foreground' : ''}>
                      {msg.avatar}
                    </AvatarFallback>
                  </Avatar>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between mb-1">
                      <p className={`text-sm font-medium truncate py-0 leading-none ${msg.unread ? 'text-primary' : ''}`}>
                        {msg.sender}
                      </p>
                      <span className="text-[10px] text-muted-foreground ml-2 shrink-0">{msg.time}</span>
                    </div>
                    <div className="flex items-center gap-2 mb-1">
                      <Badge variant="secondary" className="text-[10px] h-4 py-0 px-1">{msg.role}</Badge>
                    </div>
                    <p className={`text-xs truncate ${msg.unread ? 'text-foreground font-medium' : 'text-muted-foreground'}`}>
                      {msg.preview}
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Message Panel Placeholder */}
        <div className="hidden md:flex flex-1 items-center justify-center bg-muted/10 p-8">
          <div className="text-center">
            <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-muted mb-4">
              <Search className="h-8 w-8 text-muted-foreground" />
            </div>
            <h3 className="text-lg font-medium">Select a conversation</h3>
            <p className="text-sm text-muted-foreground mt-2 max-w-sm mx-auto">
              Choose a message from the list on the left to view its contents, or start a new conversation.
            </p>
          </div>
        </div>
      </Card>
    </div>
  );
}