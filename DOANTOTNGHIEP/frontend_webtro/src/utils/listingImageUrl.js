const storagePath = /^(?:https?:\/\/(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?)?\/api(?=\/files\/)/i;

export function resolveListingImageUrl(url, apiBaseUrl = '/api') {
  return url?.replace(storagePath, () => apiBaseUrl.replace(/\/$/, ''));
}
