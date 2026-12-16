import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request });
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  const isAuthRoute = request.nextUrl.pathname.startsWith("/login") || request.nextUrl.pathname.startsWith("/auth/callback");
  const isPublicRoute =
    isAuthRoute ||
    request.nextUrl.pathname === "/welcome" ||
    request.nextUrl.pathname.startsWith("/models/");

  if (!url || !key) {
    if (isPublicRoute) return response;
    const loginUrl = request.nextUrl.clone();
    loginUrl.pathname = "/login";
    loginUrl.searchParams.set("reason", "configuration");
    return NextResponse.redirect(loginUrl);
  }

  const supabase = createServerClient(url, key, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
      },
    },
  });

  // getClaims validates the JWT and refreshes an expiring session when necessary.
  const { data } = await supabase.auth.getClaims();
  const claims = data?.claims;
  if (!claims && !isPublicRoute) {
    const destUrl = request.nextUrl.clone();
    if (request.nextUrl.pathname === "/") {
      destUrl.pathname = "/welcome";
      return NextResponse.redirect(destUrl);
    }
    destUrl.pathname = "/login";
    destUrl.searchParams.set("next", request.nextUrl.pathname);
    return NextResponse.redirect(destUrl);
  }
  if (claims && request.nextUrl.pathname.startsWith("/login")) {
    const home = request.nextUrl.clone();
    home.pathname = "/";
    home.search = "";
    return NextResponse.redirect(home);
  }
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|models/|.*\\.(?:svg|png|jpg|jpeg|gif|webp|json|bin|gz|glb|gltf)$).*)"],
};
