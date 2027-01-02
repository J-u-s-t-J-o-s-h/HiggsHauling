import type { Metadata } from 'next'

export const origin = 'https://www.higgshauling.com'
export const home = origin + '/'
export const terms = origin + '/terms-and-conditions'
export const businessId = home + '#business'

export function areaUrl(slug: string) {
  return origin + '/service-areas/' + slug
}

// Only valid routes opt in. A missing route must never inherit index or a canonical.
export const publicRobots: Metadata['robots'] = {
  index: true,
  follow: true,
  googleBot: {
    index: true,
    follow: true,
    'max-video-preview': -1,
    'max-image-preview': 'large',
    'max-snippet': -1,
  },
}
