"""
Custom error handlers for ShopSense.
"""

from django.http import HttpRequest, HttpResponse, JsonResponse


def handler404(request: HttpRequest, exception=None):
    """Custom 404 error handler."""
    content = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Page Not Found - ShopSense</title>
        <style>
            body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; background: #f5f5f5; }
            .card { background: white; padding: 3rem; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); text-align: center; max-width: 400px; }
            h1 { font-size: 4rem; color: #f59e0b; margin: 0 0 1rem; }
            h2 { color: #1f2937; margin: 0 0 1rem; }
            p { color: #6b7280; margin: 0 0 2rem; }
            .btn { display: inline-block; padding: 0.75rem 1.5rem; background: #4f46e5; color: white; text-decoration: none; border-radius: 8px; margin: 0.5rem; }
            .btn:hover { background: #4338ca; }
            .btn-outline { background: white; color: #4f46e5; border: 2px solid #4f46e5; }
        </style>
    </head>
    <body>
        <div class="card">
            <h1>404</h1>
            <h2>Page Not Found</h2>
            <p>Sorry, the page you're looking for doesn't exist or has been moved.</p>
            <a href="/" class="btn">Go to Dashboard</a>
            <a href="/accounts/login/" class="btn btn-outline">Sign In</a>
        </div>
    </body>
    </html>
    """
    return HttpResponse(content, status=404, content_type='text/html')


def handler500(request: HttpRequest):
    """Custom 500 error handler."""
    content = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Server Error - ShopSense</title>
        <style>
            body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; background: #f5f5f5; }
            .card { background: white; padding: 3rem; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); text-align: center; max-width: 400px; }
            h1 { font-size: 4rem; color: #ef4444; margin: 0 0 1rem; }
            h2 { color: #1f2937; margin: 0 0 1rem; }
            p { color: #6b7280; margin: 0 0 2rem; }
            .btn { display: inline-block; padding: 0.75rem 1.5rem; background: #4f46e5; color: white; text-decoration: none; border-radius: 8px; margin: 0.5rem; }
            .btn:hover { background: #4338ca; }
            .btn-outline { background: white; color: #4f46e5; border: 2px solid #4f46e5; }
        </style>
    </head>
    <body>
        <div class="card">
            <h1>500</h1>
            <h2>Server Error</h2>
            <p>Something went wrong on our end. Our team has been notified and we're working to fix it.</p>
            <a href="/" class="btn">Try Again</a>
            <a href="/accounts/login/" class="btn" style="background: white; color: #4f46e5; border: 2px solid #4f46e5;">Go Home</a>
        </div>
    </body>
    </html>
    """
    return HttpResponse(content, status=500, content_type='text/html')


def system_status(request: HttpRequest) -> JsonResponse:
    """System health check endpoint verifying DB, cache, staticfiles, disk, and memory."""
    import os
    import shutil
    from django.conf import settings
    from django.core.cache import cache
    from django.db import connection
    from django.utils import timezone

    checks = {}
    overall_healthy = True

    # 1. Database connectivity
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        checks["database"] = {"status": "healthy", "engine": settings.DATABASES["default"]["ENGINE"]}
    except Exception as exc:
        checks["database"] = {"status": "unhealthy", "error": str(exc)}
        overall_healthy = False

    # 2. Cache check
    try:
        cache_key = "_shopsense_health_probe"
        cache.set(cache_key, "ok", timeout=5)
        val = cache.get(cache_key)
        checks["cache"] = {"status": "healthy" if val == "ok" else "degraded"}
    except Exception as exc:
        checks["cache"] = {"status": "degraded", "error": str(exc)}

    # 3. Static files availability
    static_dir = getattr(settings, "STATIC_ROOT", None) or (settings.BASE_DIR / "static")
    static_exists = os.path.exists(settings.BASE_DIR / "static")
    checks["static_files"] = {
        "status": "healthy" if static_exists else "unhealthy",
        "static_root": str(static_dir),
    }
    if not static_exists:
        overall_healthy = False

    # 4. Disk space
    try:
        usage = shutil.disk_usage(settings.BASE_DIR)
        free_mb = round(usage.free / (1024 * 1024), 2)
        disk_ok = free_mb >= 100
        checks["disk_space"] = {
            "status": "healthy" if disk_ok else "warning",
            "free_mb": free_mb,
            "total_gb": round(usage.total / (1024 * 1024 * 1024), 2),
        }
    except Exception as exc:
        checks["disk_space"] = {"status": "unknown", "error": str(exc)}

    # 5. Memory usage (psutil if available, fallback to process info)
    try:
        import psutil
        vm = psutil.virtual_memory()
        checks["memory"] = {
            "status": "healthy" if vm.percent < 95.0 else "warning",
            "used_percent": vm.percent,
            "available_mb": round(vm.available / (1024 * 1024), 2),
        }
    except ImportError:
        checks["memory"] = {"status": "healthy", "note": "psutil not installed; OS memory check skipped"}

    status_code = 200 if overall_healthy else 503
    return JsonResponse(
        {
            "status": "healthy" if overall_healthy else "unhealthy",
            "timestamp": timezone.now().isoformat(),
            "service": "ShopSense Platform",
            "checks": checks,
        },
        status=status_code,
    )
