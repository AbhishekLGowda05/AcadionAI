import { NextRequest, NextResponse } from 'next/server';
import { cookies } from 'next/headers';

export async function POST(request: NextRequest) {
  try {
    const cookieStore = await cookies();
    const refresh_token = cookieStore.get('refresh_token')?.value;

    if (!refresh_token) {
      return NextResponse.json(
        { detail: "No refresh token available" },
        { status: 401 }
      );
    }

    const apiUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
    
    // Note: Adjust the payload format to whatever FastAPI expects for the refresh endpoint.
    // Commonly OAuth2 refresh requests are x-www-form-urlencoded or JSON
    const backendResponse = await fetch(`${apiUrl}/auth/refresh`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        refresh_token,
      }),
    });

    if (!backendResponse.ok) {
      // If the refresh token is invalid or expired, purge cookies and fail
      cookieStore.delete('access_token');
      cookieStore.delete('refresh_token');
      
      const errorData = await backendResponse.json().catch(() => null);
      return NextResponse.json(
        { detail: errorData?.detail || 'Token refresh failed' },
        { status: 401 } // 401 will trigger the UI to global-purge
      );
    }

    const data = await backendResponse.json();
    const { access_token, refresh_token: new_refresh_token } = data;

    // Detect if original token was a session cookie (no maxAge) or persistent.
    // Next.js cookies API doesn't easily expose the original maxAge when reading.
    // For safety, we match the standard 7-day extended cycle if returning a new refresh token.
    const cookieOptions = {
      httpOnly: true,
      path: '/',
      secure: process.env.NODE_ENV === 'production',
      sameSite: 'lax' as const,
      // Fallback: If your backend returns how long it lasts, use it here, 
      // else apply a safe default.
      maxAge: 7 * 24 * 60 * 60,
    };
    
    cookieStore.set('access_token', access_token, cookieOptions);
    
    // Some backends rotate the refresh token too
    if (new_refresh_token) {
      cookieStore.set('refresh_token', new_refresh_token, cookieOptions);
    }

    return NextResponse.json({ success: true }, { status: 200 });

  } catch (error) {
    console.error('Refresh Proxy Error:', error);
    return NextResponse.json(
      { detail: 'Internal Server Error' },
      { status: 500 }
    );
  }
}
