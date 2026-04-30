"use client";

import React, { useEffect, useMemo, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { School, User, Lock, Eye, EyeOff, Loader2 } from "lucide-react";
import Image from 'next/image';
import { useAppDispatch } from '@/store';
import { fetchMeThunk, loginThunk, logoutThunk, setAuthSession } from '@/store/auth/authSlice';
import type { AuthUser } from '@/lib/api/types';
import { toast } from 'sonner';

export default function LoginPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const dispatch = useAppDispatch();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [banner, setBanner] = useState('');
  const [lockout, setLockout] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [username, setUsername] = useState('');
  const defaultSchoolId = useMemo(() => {
    const envSchoolId = process.env.NEXT_PUBLIC_SCHOOL_ID;
    return envSchoolId ? String(parseInt(envSchoolId, 10)) : '';
  }, []);
  const [schoolId, setSchoolId] = useState(defaultSchoolId);
  const [password, setPassword] = useState('');
  const [demoLoading, setDemoLoading] = useState<string | null>(null);

  useEffect(() => {
    if (searchParams.get('reset') === 'success') {
      setBanner('Password reset successfully. Please log in with your new password.');
      toast.success('Password reset successfully.');
      const timer = window.setTimeout(() => {
        setBanner('');
        router.replace('/login');
      }, 5000);
      return () => window.clearTimeout(timer);
    }
    if (searchParams.get('demo') === '1') {
      toast.info('demo page');
      router.replace('/login');
    }
  }, [router, searchParams]);

  const usernameRegex = /^[a-z0-9_]{3,50}$/;

  const createDemoBearerToken = (role: 'admin' | 'superadmin' | 'frontdesk') => {
    const payload = btoa(
      JSON.stringify({
        sub: `demo-${role}`,
        role,
        school_id: parseInt(defaultSchoolId || '3', 10),
        exp: Math.floor(Date.now() / 1000) + 3600,
      })
    );
    return `demo.${payload}.signature`;
  };

  const handleDemoLogin = async (role: 'admin' | 'superadmin' | 'frontdesk') => {
    setError('');
    setDemoLoading(role);
    const schoolIdNumber = parseInt(defaultSchoolId || schoolId || '3', 10);
    const demoUser: AuthUser = {
      user_id: `demo-${role}`,
      username: role === 'frontdesk' ? 'front_desk_demo' : `${role}_demo`,
      first_name: role === 'frontdesk' ? 'Front' : role === 'superadmin' ? 'Super' : 'Admin',
      last_name: role === 'frontdesk' ? 'Desk' : 'User',
      role,
      school_id: schoolIdNumber,
      is_active: true,
      phone_number: '+919999999999',
      profile_picture_url: null,
    };

    const accessToken = createDemoBearerToken(role);
    const refreshToken = `demo-refresh-${role}-${Date.now()}`;
    dispatch(setAuthSession({ accessToken, refreshToken, user: demoUser }));
    toast.success(`Logged in as ${role}`);
    setUsername(demoUser.username);
    setSchoolId(String(schoolIdNumber));
    setPassword('DemoPass@123');
    setDemoLoading(null);
    router.push('/dashboard');
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setFieldErrors({});
    if (!usernameRegex.test(username)) {
      setFieldErrors({ username: 'Username must be 3-50 chars and use lowercase letters, numbers, or underscores.' });
      return;
    }
    if (password.length < 8) {
      setFieldErrors({ password: 'Password must be at least 8 characters.' });
      return;
    }

    setLoading(true);
    toast.info('loggin in');

    try {
      const loginResult = await dispatch(loginThunk({ username, school_id: parseInt(schoolId, 10), password }));
      if (loginThunk.rejected.match(loginResult)) {
        const status = loginResult.payload?.status;
        const rawMessage = loginResult.payload?.message ?? '';
        if (status === 401) {
          if (rawMessage.includes('deactivated')) {
            setError('Your account has been deactivated. Contact your administrator.');
            toast.error('Account deactivated.');
            return;
          }
          if (rawMessage.includes('Too many')) {
            setError('Too many attempts. Please wait 15 minutes.');
            toast.error('Too many attempts. Please wait 15 minutes.');
            setLockout(true);
            window.setTimeout(() => setLockout(false), 15 * 60 * 1000);
            return;
          }
          setError('Incorrect username or password.');
          toast.error('Incorrect username or password.');
          return;
        }
        if (status === 422) {
          setFieldErrors(loginResult.payload?.fieldErrors ?? {});
          setError('Validation failed.');
          return;
        }
        setError(rawMessage || 'Login failed. Please try again.');
        toast.error(rawMessage || 'Login failed.');
        return;
      }

      const meResult = await dispatch(fetchMeThunk());

      if (fetchMeThunk.fulfilled.match(meResult)) {
        const role = meResult.payload.role;
        if (!['admin', 'superadmin', 'frontdesk'].includes(role)) {
          await dispatch(logoutThunk());
          setError("You don't have access to this interface.");
          return;
        }
      }
      toast.success('Logged in');
      router.push('/dashboard');
    } catch {
      setError('Unexpected error during login.');
      toast.error('Unexpected error during login.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-screen w-full bg-background overflow-hidden relative selection:bg-primary/20">
      
      {/* LEFT PANE - Image Overlay */}
      <div className="hidden lg:flex w-[60%] relative flex-col justify-center items-center text-center px-10">
        <div className="absolute inset-0 z-0">
          <Image 
            src="/school-bg.png" 
            alt="School Campus"
            className="object-cover"
            fill
            priority
          />
          {/* Blue-ish Glassmorphism Overlay */}
          <div className="absolute inset-0 bg-blue-900/40 mix-blend-multiply" />
          <div className="absolute inset-0 bg-gradient-to-t from-background/90 via-background/20 to-transparent" />
        </div>

        <div className="relative z-10 glass-panel p-10 rounded-2xl border border-white/10 shadow-2xl backdrop-blur-md bg-black/20 text-white max-w-2xl">
          <h1 className="text-5xl font-extrabold tracking-tight mb-4 text-transparent bg-clip-text bg-gradient-to-br from-white to-white/70">
            Tapasya Vidyanikethan
          </h1>
          <p className="text-lg text-white/90 font-medium">
            Welcome to the demo! Sign in to explore the admin dashboard.
          </p>
        </div>
      </div>

      {/* RIGHT PANE - Form Card */}
      <div className="flex w-full lg:w-[40%] items-center justify-center p-8 z-10 bg-background/95 backdrop-blur shadow-2xl">
        <Card className="w-full max-w-[420px] shadow-none border-none bg-transparent lg:bg-card lg:border lg:shadow-xl rounded-2xl overflow-hidden transition-all duration-300">
          <CardHeader className="space-y-3 pb-6 text-center">
            <CardTitle className="text-3xl font-bold tracking-tight">Sign In</CardTitle>
            <CardDescription className="text-muted-foreground font-medium">
              Enter your credentials
            </CardDescription>
          </CardHeader>
          
          <CardContent>
            <form onSubmit={handleLogin} className="space-y-6">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <Button type="button" variant="outline" disabled={loading || !!demoLoading} onClick={() => handleDemoLogin('admin')}>
                  {demoLoading === 'admin' ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Demo Admin'}
                </Button>
                <Button type="button" variant="outline" disabled={loading || !!demoLoading} onClick={() => handleDemoLogin('superadmin')}>
                  {demoLoading === 'superadmin' ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Demo Super Admin'}
                </Button>
                <Button type="button" variant="outline" disabled={loading || !!demoLoading} onClick={() => handleDemoLogin('frontdesk')}>
                  {demoLoading === 'frontdesk' ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Demo Front Desk'}
                </Button>
              </div>
              <div className="space-y-5">
                {banner && (
                  <div className="p-3 bg-green-100 text-green-700 border border-green-200 rounded-lg text-sm font-medium">
                    {banner}
                  </div>
                )}
                {error && (
                  <div className="p-3 bg-destructive/15 text-destructive border border-destructive/20 rounded-lg text-sm font-medium animate-in slide-in-from-top-1">
                    {error}
                  </div>
                )}
                
                <div className="space-y-2 group">
                  <Label htmlFor="school_id" className="text-xs font-semibold text-muted-foreground uppercase tracking-wider pl-1">
                    School Domain ID
                  </Label>
                  <div className="relative">
                    <School className="absolute left-3 top-3 h-4 w-4 text-muted-foreground group-focus-within:text-primary transition-colors" />
                    <Input
                      id="school_id"
                      type="number"
                      placeholder="School ID"
                      className="pl-10 h-11 bg-muted/20 border-muted/50 focus-visible:ring-primary/50 transition-all rounded-xl"
                      value={schoolId}
                      onChange={(e) => setSchoolId(e.target.value)}
                      disabled={Boolean(defaultSchoolId)}
                      required
                    />
                  </div>
                  {fieldErrors.school_id && <p className="text-sm text-destructive">{fieldErrors.school_id}</p>}
                </div>

                <div className="space-y-2 group">
                  <Label htmlFor="username" className="text-xs font-semibold text-muted-foreground uppercase tracking-wider pl-1">
                    Username
                  </Label>
                  <div className="relative">
                    <User className="absolute left-3 top-3 h-4 w-4 text-muted-foreground group-focus-within:text-primary transition-colors" />
                    <Input
                      id="username"
                      type="text"
                      placeholder="admin_user"
                      className="pl-10 h-11 bg-muted/20 border-muted/50 focus-visible:ring-primary/50 transition-all rounded-xl"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      onBlur={() => {
                        if (username && !usernameRegex.test(username)) {
                          setFieldErrors((prev) => ({
                            ...prev,
                            username: 'Username must be 3-50 chars and use lowercase letters, numbers, or underscores.',
                          }));
                        } else {
                          setFieldErrors((prev) => {
                            const next = { ...prev };
                            delete next.username;
                            return next;
                          });
                        }
                      }}
                      required
                    />
                  </div>
                  {fieldErrors.username && <p className="text-sm text-destructive">{fieldErrors.username}</p>}
                </div>

                <div className="space-y-2 group">
                  <Label htmlFor="password" className="text-xs font-semibold text-muted-foreground uppercase tracking-wider pl-1">
                    Password
                  </Label>
                  <div className="relative">
                    <Lock className="absolute left-3 top-3 h-4 w-4 text-muted-foreground group-focus-within:text-primary transition-colors" />
                    <Input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      placeholder="••••••••"
                      className="pl-10 pr-10 h-11 bg-muted/20 border-muted/50 focus-visible:ring-primary/50 transition-all rounded-xl font-mono text-lg"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-3 text-muted-foreground hover:text-foreground transition-colors outline-none focus:text-foreground"
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                  {fieldErrors.password && <p className="text-sm text-destructive">{fieldErrors.password}</p>}
                </div>
              </div>

              <Button 
                type="submit" 
                className="w-full h-12 rounded-xl text-md font-bold shadow-lg shadow-primary/25 hover:shadow-primary/40 transition-all hover:-translate-y-0.5 active:translate-y-0 relative overflow-hidden group"
                disabled={loading || lockout || !!demoLoading}
              >
                <div className="absolute inset-0 bg-white/20 translate-y-full group-hover:translate-y-0 transition-transform duration-300 ease-out" />
                {loading ? <Loader2 className="h-5 w-5 animate-spin" /> : 'Sign In securely'}
              </Button>
              <Button type="button" variant="link" className="w-full" onClick={() => router.push('/forgot-password')}>
                Forgot password?
              </Button>
            </form>
          </CardContent>
          <CardFooter className="flex justify-center border-t border-muted/40 pt-4 pb-6 bg-muted/10">
            <p className="text-xs text-muted-foreground font-medium">Secure login</p>
          </CardFooter>
        </Card>
      </div>
    </div>
  );
}
