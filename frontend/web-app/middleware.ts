import { NextRequest, NextResponse } from 'next/server';

const PUBLIC_ROUTES = ['/login', '/forgot-password'];

const ROLE_ROUTES: Record<string, string[]> = {
  super_admin: ['/admin', '/schools', '/settings', '/system', '/profile', '/ai-timetable-generator'],
  admin: ['/finance', '/hr', '/reports', '/files', '/academics', '/teachers', '/discounts', '/invoices', '/ai-timetable-generator', '/subjects', '/classes', '/exams', '/grades', '/co-attainment', '/results', '/analytics', '/attendance', '/students', '/clubs-activities', '/achievements', '/leave-management', '/task-manager', '/staff-management', '/departments', '/staff-wall', '/staff-attendance', '/payments', '/vouchers', '/discount', '/refund', '/budget', '/fee-components', '/fee-templates', '/class-assignments', '/student-overrides', '/student-discounts', '/albums', '/products'],
  accountant: ['/finance', '/reports', '/discounts', '/invoices', '/payments', '/vouchers', '/budget', '/fee-components', '/fee-templates', '/class-assignments'],
  teacher: ['/students', '/attendance', '/marks', '/results', '/tasks', '/timetables', '/exams', '/grades', '/co-attainment', '/analytics', '/leave-management', '/task-manager'],
  student: ['/marks', '/report-cards', '/attendance', '/fees', '/subjects', '/exams', '/grades', '/results'],
};

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const isPublic = PUBLIC_ROUTES.some((route) => pathname.startsWith(route));
  if (isPublic) return NextResponse.next();

  const sessionCookie = request.cookies.get('acadion_session');
  if (!sessionCookie) {
    const loginUrl = new URL('/login', request.url);
    loginUrl.searchParams.set('redirect', pathname);
    return NextResponse.redirect(loginUrl);
  }

  const roleCookie = request.cookies.get('acadion_user_role')?.value;
  // Fallbacks: assume admin logic if missing but session exists, to prevent hard lock out in dev if needed, 
  // but strictly we check the map
  if (roleCookie && pathname !== '/' && pathname !== '/dashboard') {
    const allProtectedRoutes = Array.from(new Set(Object.values(ROLE_ROUTES).flat()));
    const isProtected = allProtectedRoutes.some((route) => pathname.startsWith(route));
    
    if (isProtected) {
      const roleRoutes = ROLE_ROUTES[roleCookie as keyof typeof ROLE_ROUTES] || [];
      const isAllowed = roleRoutes.some((route) => pathname.startsWith(route));
      if (!isAllowed) {
        return NextResponse.redirect(new URL('/', request.url));
      }
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: ['/((?!_next/static|_next/image|favicon.ico|api/).*)'],
};
