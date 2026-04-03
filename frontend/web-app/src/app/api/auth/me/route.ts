import { NextRequest, NextResponse } from 'next/server';
import { cookies } from 'next/headers';

export async function GET(request: NextRequest) {
  try {
    const cookieStore = await cookies();
    const access_token = cookieStore.get('access_token')?.value;

    if (!access_token) {
      return NextResponse.json(
        { detail: "No access token available. Please login." },
        { status: 401 }
      );
    }

    const apiUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
    
    const backendResponse = await fetch(`${apiUrl}/auth/me`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${access_token}`
      },
    });

    if (!backendResponse.ok) {
      // Typically, if /me fails with a 401, the token is invalid or expired.
      // We pass the 401 back to let the frontend components optionally trigger the `/refresh` proxy explicitly.
      return NextResponse.json(
        { detail: 'Failed to fetch user profile' },
        { status: backendResponse.status }
      );
    }

    const data = await backendResponse.json();
    
    // We expect user schema from backend conforming to (username, role, school_id, global_admin boolean)
    return NextResponse.json(data, { status: 200 });

  } catch (error) {
    console.error('Identity Proxy Error:', error);
    return NextResponse.json(
      { detail: 'Internal Server Error' },
      { status: 500 }
    );
  }
}
