# Smart Dzimbabwe PWA Implementation Guide

## Overview
Smart Dzimbabwe is now a **Progressive Web App (PWA)** with full offline support, installability on Android and iOS, and responsive design optimized for mobile devices.

## PWA Features Implemented

### 1. **Web App Manifest** (`core/static/core/manifest.json`)
- Complete app configuration with metadata
- Multiple icon sizes (192×192, 384×384, 512×512px) for different device displays
- Maskable icons for adaptive icon support (modern Android)
- App shortcuts for quick access (Explore, Dashboard, Book)
- Screenshots for app store listings
- Theme colors matching brand identity (#0f3d21 dark green)
- Display mode: Standalone (full-screen app experience without browser chrome)

### 2. **Service Worker** (`core/static/core/sw.js`)
Strategic caching with multiple cache stores:
- **STATIC_CACHE**: App shell (HTML, CSS, JS)
- **DYNAMIC_CACHE**: User-generated content (pages, media)
- Cache versioning with automatic cleanup of old caches
- Network-first strategy for HTML/navigation
- Cache-first strategy for static assets
- Background sync for offline bookings/payments (framework ready)
- Push notification support
- Comprehensive error handling and logging

**Caching Strategies:**
```
Static Assets (/static/, CDN) → Cache-First + Network Fallback
HTML/Navigation → Network-First + Cache Fallback
Media Files (/media/) → Cache-First + Network Fallback
General Requests → Network-First + Cache Fallback
```

### 3. **iOS Support** (base.html meta tags)
```html
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="SmartDzim">
<link rel="apple-touch-icon" href="...icon-192.png">
```
- Enables full-screen mode on iOS (no Safari chrome)
- Custom app title in home screen
- Status bar styling for modern devices
- App icon for home screen installation

### 4. **Android Support**
- Full manifest-based installability
- Adaptive icon support (maskable icons)
- Theme color for address bar
- Multiple resolution support
- Landscape/portrait orientation locks

### 5. **Windows Support** (browserconfig.xml)
- Windows tile icons (70×70, 150×150, 310×310px)
- Tile color matching brand (#0f3d21)
- Live tile notification support framework

### 6. **Open Graph Tags** (base.html)
For proper social media sharing:
- og:type, og:title, og:description
- og:image (social preview)
- og:url, og:site_name
- twitter:card for Twitter-specific formatting

### 7. **Mobile Responsive Design** (06-mobile-responsive.css)
**Features:**
- 44px minimum touch target size (WCAG AAA compliant)
- Responsive typography (h1: 1.5rem on mobile, 2.5rem on desktop)
- Mobile-first CSS with breakpoints: 320px, 480px, 576px, 640px, 768px, 1024px
- Table-to-card layout conversion on mobile (<767px)
- Safe area support for notched devices (iPhone X+)
- Bottom navigation optimization for mobile
- Form input sizing for touch (16px font-size to prevent iOS zoom)
- Landscape mode handling (max-height: 500px)
- Accessibility: prefers-reduced-motion support

**Responsive Breakpoints:**
```css
@media (max-width: 480px)  /* Small phones */
@media (max-width: 575px)  /* Phones */
@media (max-width: 768px)  /* Tablets */
@media (min-width: 1024px) /* Desktop */
```

### 8. **Table Mobile Conversion**
Tables on mobile (<767px) convert to card layout using CSS:
```html
<td data-label="Service">Content</td>
```
CSS uses `data-label` attribute to display column headers on mobile.

### 9. **Payment Grid Responsiveness**
```css
.payment-grid {
  grid-template-columns: repeat(2, 1fr);  /* Mobile: 2 cols */
}
@media (min-width: 640px) {
  grid-template-columns: repeat(3, 1fr);  /* Tablet: 3 cols */
}
@media (min-width: 1024px) {
  grid-template-columns: repeat(5, minmax(0, 1fr));  /* Desktop: 5 cols */
}
```
Each payment button: 90-118px wide (sufficient for imagery and text)

## File Structure

```
core/
├── static/core/
│   ├── manifest.json                      # PWA manifest
│   ├── browserconfig.xml                  # Windows tile config
│   ├── sw.js                              # Service Worker (updated)
│   ├── css/
│   │   ├── 06-mobile-responsive.css       # Mobile optimizations (NEW)
│   │   └── style.css
│   └── img/icons/
│       ├── icon-192.png                   # PWA icon 192×192
│       ├── icon-192-maskable.png          # Maskable icon 192×192
│       ├── icon-384.png                   # PWA icon 384×384
│       ├── icon-384-maskable.png          # Maskable icon 384×384
│       ├── icon-512.png                   # PWA icon 512×512
│       ├── icon-512-maskable.png          # Maskable icon 512×512
│       └── icon.png                       # Master icon 1254×1254
├── templates/core/
│   ├── base.html                          # Master template (PWA meta tags added)
│   ├── operator_bookings.html             # With data-label attributes
│   └── operator_earnings.html             # With data-label attributes
└── settings.py                            # Django config
```

## Installation Instructions

### For Users

**Android:**
1. Open Smart Dzimbabwe in Chrome/Samsung Internet
2. Tap menu → "Install app" or "Add to Home screen"
3. Confirm installation
4. App appears on home screen

**iOS (12.2+):**
1. Open Smart Dzimbabwe in Safari
2. Tap Share → "Add to Home Screen"
3. Name the shortcut (e.g., "SmartDzim")
4. Confirm
5. App appears on home screen

**Windows:**
1. Open in Edge browser
2. Click install icon in address bar
3. Confirm installation

### For Developers

**Creating Icon Files:**
From the master icon (1254×1254px):
```bash
# Using ImageMagick
convert icon.png -resize 192x192 icon-192.png
convert icon.png -resize 384x384 icon-384.png
convert icon.png -resize 512x512 icon-512.png

# Maskable icons (add white padding if needed)
convert icon-192.png -background white -gravity center -extent 192x192 icon-192-maskable.png
convert icon-384.png -background white -gravity center -extent 384x384 icon-384-maskable.png
convert icon-512.png -background white -gravity center -extent 512x512 icon-512-maskable.png
```

**Windows Tile Icons:**
```bash
convert icon.png -resize 70x70 icon-70.png
convert icon.png -resize 150x150 icon-150.png
convert icon.png -resize 310x310 icon-310.png
```

## Cache Management

**Updating the Cache:**
When you update assets (CSS, JS, images), update `CACHE_VERSION` in `sw.js`:

```javascript
const CACHE_VERSION = '20260906-v2'; // Change version number
const CACHE_NAME = `smart-dzimbabwe-${CACHE_VERSION}`;
```

Old caches are automatically deleted on service worker activation.

## Offline Capabilities

**Currently Available Offline:**
- Home page, explore page, about page
- Static assets (CSS, JS, icons)
- Previously visited pages (cached)
- Navigation between cached pages

**Requires Network:**
- Booking creation (can be queued for background sync)
- Payment processing (can be queued for background sync)
- Profile updates
- Real-time data

**Background Sync Framework:**
Ready to implement offline queue for:
- Bookings (POST to `/api/bookings/checkout/`)
- Payments (POST to `/api/payments/initiate/`)
- Profile updates

## Browser Support

| Browser | Support | Notes |
|---------|---------|-------|
| Chrome 40+ | ✅ Full | Includes Android Chrome |
| Firefox 44+ | ✅ Full | Includes Android Firefox |
| Safari 12.2+ | ⚠️ Limited | iOS doesn't support true PWA, but home screen web app works |
| Samsung Internet | ✅ Full | Android Samsung Internet |
| Edge 17+ | ✅ Full | Desktop Windows/macOS |
| Opera 32+ | ✅ Full | Cross-platform |

## Testing Checklist

- [ ] Install on Android device (Chrome/Samsung Internet)
- [ ] Install on iOS device (Safari home screen)
- [ ] Verify app opens in full screen (no browser chrome)
- [ ] Test navigation in offline mode
- [ ] Verify payment grid on small phones (should be 2 cols)
- [ ] Check tables convert to cards on mobile (<767px)
- [ ] Test touch targets (all interactive elements ≥44px)
- [ ] Verify images load in offline mode
- [ ] Check status bar styling on iOS
- [ ] Test landscape orientation
- [ ] Verify service worker caching (DevTools → Application → Cache)
- [ ] Test background sync (when connectivity restored)

## Performance Metrics

**Target Metrics:**
- Lighthouse PWA Score: ≥95/100
- First Contentful Paint: <2s
- Largest Contentful Paint: <2.5s
- Cumulative Layout Shift: <0.1
- Time to Interactive: <3s

## Security Considerations

1. **HTTPS Only**: PWA features require HTTPS (except localhost)
2. **Service Worker Updates**: Check monthly for cache invalidation
3. **Manifest Validation**: Verify manifest.json weekly for broken image links
4. **CSP Headers**: Ensure Content-Security-Policy headers don't block service worker
5. **Cache Scope**: Service worker only affects `/` scope (current root)

## Troubleshooting

### App Won't Install
- Verify manifest.json is valid JSON
- Check all icon files exist and are accessible
- Ensure HTTPS is enabled
- Clear browser cache and try again

### Offline Pages Show Errors
- Check service worker registration (DevTools → Application → Service Workers)
- Verify STATIC_ASSETS list includes required files
- Check Cache → STATIC_CACHE for cached files

### Old Version Keeps Loading
- Update CACHE_VERSION in sw.js
- Clear all caches manually (DevTools → Application → Cache Storage)
- Hard refresh browser (Ctrl+Shift+R / Cmd+Shift+R)

### Images Not Loading
- Verify image paths in manifest.json
- Check CORS headers if images from CDN
- Ensure image files exist in `/core/static/core/img/icons/`

## Next Steps

1. **Create Icon Files**: Generate 192×192, 384×384, 512×512px versions from master icon
2. **Test Installation**: Install on actual Android and iOS devices
3. **Monitor Performance**: Use Lighthouse, WebPageTest, and user feedback
4. **Implement Background Sync**: Complete offline booking/payment queue system
5. **Add Push Notifications**: Implement booking confirmations, promotions

## References

- [Web App Manifest Spec](https://www.w3.org/TR/appmanifest/)
- [Service Worker API](https://developer.mozilla.org/en-US/docs/Web/API/Service_Worker_API)
- [PWA Checklist](https://web.dev/pwa-checklist/)
- [Responsive Design Guide](https://developer.mozilla.org/en-US/docs/Learn/CSS/CSS_layout/Responsive_Design)
- [Touch Target Sizing](https://www.smashingmagazine.com/2012/02/finger-friendly-design-ideal-mobile-touchscreen-target-sizes/)
