const sites = {
  github: 'https://omiechoudhary.github.io/AgentLoadLab/',
  cloudflare: 'https://scaleahead.ai/',
}

function target(value = 'github') {
  if (value !== 'github' && value !== 'cloudflare')
    throw new Error('Expected deployment target github or cloudflare')
  return value
}

export function deployment(env: NodeJS.ProcessEnv = process.env) {
  const host = target(env.SITE_TARGET)
  const canonical = target(env.SITE_CANONICAL_TARGET)
  return {
    host,
    base: new URL(sites[host]).pathname,
    url: sites[host],
    canonical: sites[canonical],
    indexable: host === canonical,
  }
}
