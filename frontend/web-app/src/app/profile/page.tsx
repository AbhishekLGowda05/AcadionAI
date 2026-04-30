'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { useAppSelector } from '@/store';
import { toast } from 'sonner';

export default function ProfilePage() {
  const router = useRouter();
  const user = useAppSelector((state) => state.auth.user);
  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(' ').trim();
  const initials = fullName
    ? fullName.split(' ').map((s) => s[0]).join('').slice(0, 2).toUpperCase()
    : user?.username?.slice(0, 2).toUpperCase() ?? 'NA';

  useEffect(() => {
    if (!user || !user.role) {
      toast.error('Access denied. Please login with a valid role.');
      router.push('/');
    }
  }, [router, user]);

  if (!user || !user.role) {
    return null;
  }

  return (
    <div className="grid gap-4 p-6 md:grid-cols-3">
      <Card className="md:col-span-1">
        <CardHeader>
          <CardTitle>Profile</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col items-center gap-3">
          <Avatar className="h-20 w-20">
            <AvatarImage src={user.profile_picture_url ?? ''} alt={user.username} />
            <AvatarFallback>{initials}</AvatarFallback>
          </Avatar>
          <p className="text-lg font-semibold">{fullName || user.username}</p>
          <p className="text-sm uppercase text-muted-foreground">{user.role}</p>
        </CardContent>
      </Card>

      <Card className="md:col-span-2">
        <CardHeader>
          <CardTitle>Account Details</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          <p><span className="font-medium">Username:</span> {user.username}</p>
          <p><span className="font-medium">School ID:</span> {user.school_id}</p>
          <p><span className="font-medium">Phone Number:</span> {user.phone_number ?? 'Not set'}</p>
          <p><span className="font-medium">User ID:</span> {user.user_id}</p>
          <p><span className="font-medium">Status:</span> {user.is_active === false ? 'Inactive' : 'Active'}</p>
        </CardContent>
      </Card>
    </div>
  );
}
