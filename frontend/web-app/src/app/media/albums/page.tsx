import React from "react";
import { getAlbums } from "@/lib/mock-data/media";
import { Button } from "@/components/ui/button";
import { Plus, Image as ImageIcon, Search } from "lucide-react";
import { Input } from "@/components/ui/input";

export default async function AlbumsPage() {
  const albums = await getAlbums();

  return (
    <div className="flex flex-col gap-6 w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Media Albums</h1>
          <p className="text-muted-foreground mt-2">
            Institutional galleries, event photographs, and PR artifacts.
          </p>
        </div>
        <Button size="sm">
          <Plus className="mr-2 h-4 w-4" /> Create Album
        </Button>
      </div>

      <div className="flex items-center justify-between">
        <div className="relative w-80">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input placeholder="Search event galleries..." className="pl-8 bg-muted/20" />
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {albums.map((album) => (
          <div key={album.id} className="group relative rounded-xl border border-border shadow-sm overflow-hidden bg-card hover:shadow-md transition-shadow cursor-pointer flex flex-col h-full">
            <div className="aspect-[4/3] w-full bg-muted/40 flex items-center justify-center relative overflow-hidden">
               <ImageIcon className="h-10 w-10 text-muted-foreground/30 group-hover:scale-110 transition-transform duration-500" />
               <div className="absolute inset-0 bg-primary/0 group-hover:bg-primary/5 transition-colors duration-300" />
            </div>
            <div className="p-4 flex flex-col flex-grow justify-between gap-3">
               <div>
                 <h3 className="font-semibold text-foreground leading-tight line-clamp-2">{album.title}</h3>
                 <p className="text-xs text-muted-foreground mt-1">{album.eventDate}</p>
               </div>
               <div className="text-xs font-medium text-primary bg-primary/10 self-start px-2 py-1 rounded-md">
                 {album.imageCount} Artifacts
               </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}