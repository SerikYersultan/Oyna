const fallback = '/art/pitch-1.svg'
const courtArtwork = /^\/art\/court-(badminton|basketball|padel|tennis|volleyball)\.png$/

export function VenueImage({ url, alt = '', className, priority = false }: {
  url?: string | null
  alt?: string
  className?: string
  priority?: boolean
}) {
  const source = url || fallback
  const optimized = courtArtwork.test(source) ? source.replace(/\.png$/, '.webp') : source
  return <img className={className} src={optimized} alt={alt} width="640" height="360"
    loading={priority ? 'eager' : 'lazy'} decoding="async" fetchPriority={priority ? 'high' : undefined}
    onError={event => {
      const failed = event.currentTarget.getAttribute('src')
      if (failed !== fallback) event.currentTarget.src = failed === optimized && optimized !== source ? source : fallback
    }} />
}
