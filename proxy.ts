import { NextRequest, NextResponse } from 'next/server'
import { getAllAreaSlugs } from '@/lib/serviceAreasData'

const allowed = new Set(getAllAreaSlugs().map(slug => '/service-areas/' + slug))

// Case-insensitive filesystems may otherwise serve an existing prerendered
// file for an invalid case variant before the page's lookup ever runs.
export function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname
  if (allowed.has(path) || path === '/service-areas') return NextResponse.next()

  const missing = request.nextUrl.clone()
  missing.pathname = '/service-areas'
  return NextResponse.rewrite(missing, {
    status: 404,
    headers: { 'X-Robots-Tag': 'noindex, nofollow' },
  })
}

export const config = { matcher: '/service-areas/:path*' }
