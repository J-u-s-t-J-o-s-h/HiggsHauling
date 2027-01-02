import { notFound } from 'next/navigation'

// The service list lives at /#service-areas. Reuse the original error UI
// for the missing index and rejected paths from proxy.ts.
export default function MissingServiceArea() {
  notFound()
}
