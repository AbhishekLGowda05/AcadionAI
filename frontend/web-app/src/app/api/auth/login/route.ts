import { NextRequest, NextResponse } from 'next/server';
import { cookies } from 'next/headers';

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const { username, school_id, password, rememberMe } = body;

    if (!username || !school_id || !password) {
      return NextResponse.json(
        { detail: "Missing required fields" },
        { status: 400 }
      );
    }

    const apiUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
    
    // As per typical FastAPI OAuth2, form-data or JSON can be used. Assuming JSON based on PDF logic.
    // Ensure you align this strictly with the actual Python backend expectations. 
    const backendResponse = await fetch(`${apiUrl}/auth/login`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        username,
        school_id,
        password,
      }),
    });

    if (!backendResponse.ok) {
      const errorData = await backendResponse.json().catch(() => null);
      return NextResponse.json(
        { detail: errorData?.detail || 'Authentication failed' },
        { status: backendResponse.status }
      );
    }

    const data = await backendResponse.json();
    const { access_token, refresh_token } = data;

    if (!access_token) {
      return NextResponse.json(
        { detail: 'Invalid token payload received from backend' },
        { status: 500 }
      );
    }

    // Determine cookie expiration based on Remember Me validation
    const cookieOptions = {
      httpOnly: true,
      path: '/',
      secure: process.env.NODE_ENV === 'production',
      sameSite: 'lax' as const,
      ...(rememberMe ? { maxAge: 7 * 24 * 60 * 60 } : {}), // 7 days if true, otherwise session
    };

    const cookieStore = await cookies();
    
    // Assign tokens strictly as HttpOnly
    cookieStore.set('access_token', access_token, cookieOptions);
    
    if (refresh_token) {
      cookieStore.set('refresh_token', refresh_token, cookieOptions);
    }

    return NextResponse.json({ success: true }, { status: 200 });

  } catch (error) {
    console.error('Login Proxy Error:', error);
    return NextResponse.json(
      { detail: 'Internal Server Error' },
      { status: 500 }
    );
  }
}
