'use client';

import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { forgotPassword, resetPassword, verifyOtp } from '@/lib/api/auth';
import { parseApiError } from '@/lib/api/errorHandler';

type ForgotStep = 'request' | 'verify' | 'reset';

export default function ForgotPasswordPage() {
  const router = useRouter();
  const [step, setStep] = useState<ForgotStep>('request');
  const [credential, setCredential] = useState<{ username: string; school_id: number } | null>(null);
  const [resetToken, setResetToken] = useState<string | null>(null);
  const [tokenExpiry, setTokenExpiry] = useState<number | null>(null);
  const [username, setUsername] = useState('');
  const [schoolId, setSchoolId] = useState(process.env.NEXT_PUBLIC_SCHOOL_ID ?? '');
  const [otpCode, setOtpCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const remainingSeconds = useMemo(() => {
    if (!tokenExpiry) return 0;
    return Math.max(0, Math.floor((tokenExpiry - Date.now()) / 1000));
  }, [tokenExpiry, step]);

  useEffect(() => {
    if (!tokenExpiry || step !== 'reset') return;
    const timer = window.setInterval(() => {
      if (Date.now() >= tokenExpiry) {
        resetAll();
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [step, tokenExpiry]);

  const resetAll = () => {
    setStep('request');
    setCredential(null);
    setResetToken(null);
    setTokenExpiry(null);
    setOtpCode('');
    setNewPassword('');
  };

  const requestOtp = async () => {
    setError('');
    const payload = { username, school_id: parseInt(schoolId, 10) };
    await forgotPassword(payload);
    setCredential(payload);
    setStep('verify');
    setMessage('If a matching account was found, an OTP has been sent to the registered phone number.');
  };

  const handleVerify = async () => {
    if (!credential) return;
    setError('');
    try {
      const result = await verifyOtp({ ...credential, otp_code: otpCode.trim() });
      setResetToken(result.reset_token);
      setTokenExpiry(Date.now() + result.expires_in_seconds * 1000);
      setStep('reset');
    } catch {
      setError('Invalid or expired OTP. Please request a new one.');
    }
  };

  const handleReset = async () => {
    if (!resetToken) return;
    setError('');
    try {
      await resetPassword({ reset_token: resetToken, new_password: newPassword });
      resetAll();
      router.push('/login?reset=success');
    } catch (e: unknown) {
      const parsed = parseApiError(e);
      if (parsed.message.toLowerCase().includes('expired')) {
        setError('This link has expired. Please start over.');
        resetAll();
        return;
      }
      setError(parsed.message);
    }
  };

  return (
    <div className="mx-auto max-w-md space-y-6 py-10">
      <h1 className="text-2xl font-semibold">Forgot Password</h1>
      {message && <p className="rounded border border-green-200 bg-green-50 p-3 text-sm text-green-700">{message}</p>}
      {error && <p className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      {step === 'request' && (
        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="username">Username</Label>
            <Input id="username" value={username} onChange={(e) => setUsername(e.target.value)} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="school_id">School ID</Label>
            <Input id="school_id" type="number" value={schoolId} onChange={(e) => setSchoolId(e.target.value)} />
          </div>
          <Button onClick={requestOtp}>Request OTP</Button>
        </div>
      )}

      {step === 'verify' && (
        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="otp">OTP</Label>
            <Input id="otp" value={otpCode} onChange={(e) => setOtpCode(e.target.value)} />
          </div>
          <div className="flex gap-3">
            <Button onClick={handleVerify}>Verify OTP</Button>
            <Button variant="outline" onClick={requestOtp}>Resend OTP</Button>
          </div>
        </div>
      )}

      {step === 'reset' && (
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">Token expires in {remainingSeconds}s</p>
          <div className="space-y-2">
            <Label htmlFor="new_password">New password</Label>
            <Input id="new_password" type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
          </div>
          <Button onClick={handleReset}>Reset Password</Button>
        </div>
      )}
    </div>
  );
}